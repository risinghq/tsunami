"""The claim loops: ask the site for jobs and run them until the worker stops."""

import asyncio
import logging
import socket
from pathlib import Path

import httpx2

from tsdhn.engine import JobKind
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
) -> None:
    """Enroll if needed, then run `concurrency` claim loops until cancelled.

    An empty `name` enrolls under the host name. Raises `EnrollmentRefused` or
    `WorkerRevoked` when the worker cannot authenticate.
    """
    host = socket.gethostname()
    credential = await obtain_credential(
        http, credential_file, code=enrollment_code, name=name or host[:80] or "worker"
    )
    site = Site(http, credential.token, revision, kinds)
    logger.info("worker %s serving %d job slot(s)", credential.name, concurrency)
    try:
        async with asyncio.TaskGroup() as group:
            group.create_task(_sweep_periodically(jobs_dir))
            for _ in range(concurrency):
                group.create_task(
                    claim_jobs(
                        site,
                        host=host,
                        jobs_dir=jobs_dir,
                        heartbeat_file=heartbeat_file,
                    )
                )
    except* WorkerRevoked as group_error:
        raise group_error.exceptions[0] from None


async def claim_jobs(
    site: Site, *, host: str, jobs_dir: Path, heartbeat_file: Path | None
) -> None:
    """Claim and run jobs one at a time, backing off while the site is unreachable."""
    delay = RETRY_FIRST_SECONDS
    refused = REFUSED_FIRST_SECONDS
    while True:
        try:
            job = await site.claim(host)
        except TransientInfraError as e:
            logger.warning("claim failed: %s; retrying in %.0f s", e, delay)
            await asyncio.sleep(delay)
            delay = min(delay * 2, RETRY_MAX_SECONDS)
            continue
        except ReleaseRefused as e:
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


async def _sweep_periodically(jobs_dir: Path) -> None:
    while True:
        try:
            removed = await asyncio.to_thread(sweep_stale_workspaces, jobs_dir)
            if removed:
                logger.info("removed %d stale workspace(s)", removed)
        except OSError:
            logger.exception("sweep of stale workspaces failed")
        await asyncio.sleep(SWEEP_INTERVAL_SECONDS)
