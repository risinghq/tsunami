"""The claim loops: ask the site for jobs and run them until the worker stops."""

import asyncio
import logging
import math
import socket
import time
from pathlib import Path

import httpx2

from tsdhn.domain import JobKind
from tsdhn_services.worker.credential import obtain_credential
from tsdhn_services.worker.errors import TransientInfraError
from tsdhn_services.worker.job import run_job, touch_heartbeat
from tsdhn_services.worker.site import ReleaseRefused, Site, WorkerRevoked
from tsdhn_services.worker.workspace import sweep_stale_workspaces

__all__ = ["claim_jobs", "serve"]

logger = logging.getLogger(__name__)

RETRY_FIRST_SECONDS = 1.0
RETRY_MAX_SECONDS = 60.0
# An image the release workflow did not register waits for an update; asking
# often changes nothing.
REFUSED_FIRST_SECONDS = 30.0
REFUSED_MAX_SECONDS = 600.0
SWEEP_INTERVAL_SECONDS = 3600.0
# A worker that exits for an update runs at least this long first, so a failed
# pull does not restart it in a tight loop.
UPDATE_AFTER_SECONDS = 600.0


async def serve(
    http: httpx2.AsyncClient,
    *,
    credential_file: Path,
    enrollment_code: str,
    name: str,
    revision: str | None,
    kinds: tuple[JobKind, ...],
    jobs_dir: Path,
    concurrency: int,
    heartbeat_file: Path | None,
    exit_on_update: bool = False,
) -> None:
    """Enroll if needed, then run `concurrency` claim loops until cancelled.

    With `exit_on_update`, return once the site has a newer release and the
    running jobs are done.

    An empty `name` enrolls under the host name. Raises `EnrollmentRefused` or
    `WorkerRevoked` when the worker cannot authenticate.
    """
    host = socket.gethostname()
    credential = await obtain_credential(
        http, credential_file, code=enrollment_code, name=name or host[:80] or "worker"
    )
    site = Site(http, credential.token, revision)
    slot_kinds = _slot_kinds(kinds, concurrency)
    logger.info(
        "worker %s serving %d job slot(s): %s",
        credential.name,
        concurrency,
        "; ".join(",".join(each) for each in slot_kinds),
    )
    update_after = (
        time.monotonic() + UPDATE_AFTER_SECONDS if exit_on_update else math.inf
    )
    try:
        async with asyncio.TaskGroup() as group:
            sweeper = group.create_task(_sweep_periodically(jobs_dir))
            slots = [
                group.create_task(
                    claim_jobs(
                        site,
                        host=host,
                        kinds=each,
                        jobs_dir=jobs_dir,
                        heartbeat_file=heartbeat_file,
                        update_after=update_after,
                    )
                )
                for each in slot_kinds
            ]
            await asyncio.wait(slots)
            sweeper.cancel()
    except* WorkerRevoked as group_error:
        raise group_error.exceptions[0] from None


def _slot_kinds(
    kinds: tuple[JobKind, ...], concurrency: int
) -> list[tuple[JobKind, ...]]:
    """The kinds each slot claims.

    A flood job takes an hour or more. When the worker has a slot to spare, its
    first slot claims only wave jobs, so a forecast never waits behind floods.
    """
    if concurrency > 1 and "wave" in kinds:
        forecasts: tuple[JobKind, ...] = ("wave",)
        return [forecasts] + [kinds] * (concurrency - 1)
    return [kinds] * concurrency


async def claim_jobs(
    site: Site,
    *,
    host: str,
    kinds: tuple[JobKind, ...] = ("wave",),
    jobs_dir: Path,
    heartbeat_file: Path | None,
    update_after: float = math.inf,
) -> None:
    """Claim and run jobs one at a time, backing off while the site is unreachable.

    Returns, between jobs, when the image needs an update and the monotonic clock
    is past `update_after`.
    """
    delay = RETRY_FIRST_SECONDS
    refused = REFUSED_FIRST_SECONDS
    while True:
        try:
            job = await site.claim(host, kinds)
        except TransientInfraError as e:
            logger.warning("claim failed: %s; retrying in %.0f s", e, delay)
            await asyncio.sleep(delay)
            delay = min(delay * 2, RETRY_MAX_SECONDS)
            continue
        except ReleaseRefused as e:
            if time.monotonic() >= update_after:
                logger.warning("claim refused: %s Exiting for the update", e)
                return
            logger.warning("claim refused: %s Asking again in %.0f s", e, refused)
            await asyncio.sleep(refused)
            refused = min(refused * 2, REFUSED_MAX_SECONDS)
            continue
        delay = RETRY_FIRST_SECONDS
        refused = REFUSED_FIRST_SECONDS
        touch_heartbeat(heartbeat_file)
        if job is not None:
            logger.info(
                "running %s job %s (attempt %d)", job.kind, job.job_id, job.attempt
            )
            await run_job(site, job, jobs_dir=jobs_dir, heartbeat_file=heartbeat_file)
        if site.has_newer_release and time.monotonic() >= update_after:
            logger.info("the site has a newer release; exiting for the update")
            return


async def _sweep_periodically(jobs_dir: Path) -> None:
    while True:
        try:
            removed = await asyncio.to_thread(sweep_stale_workspaces, jobs_dir)
            if removed:
                logger.info("removed %d stale workspace(s)", removed)
        except OSError:
            logger.exception("sweep of stale workspaces failed")
        await asyncio.sleep(SWEEP_INTERVAL_SECONDS)
