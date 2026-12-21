"""A worker that runs simulation jobs through the API's worker routes.

It holds no database or storage credentials. It trades a one-time enrollment
code for a token on its first start and keeps the token in a credential file.
It then claims jobs of the kinds it takes over HTTPS, runs the kernel for each
in its own workspace, PUTs the outputs to presigned URLs and reports the result.

A job ends on this worker in one of five ways. It completes. It fails, and the
API decides whether a transient failure is retried. Its lease is lost, and the
worker stops without reporting, because another attempt owns the job. The worker
is shut down, and it gives the job back so the next worker resumes it at once.
Or an operator cancels it, and the worker stops and lets the lease lapse: the
next claim's lease recovery settles a lapsed job that has a cancel request as
cancelled.
"""

import asyncio
import gzip
import json
import logging
import os
import socket
import time
from dataclasses import asdict, dataclass
from datetime import timedelta
from pathlib import Path
from typing import Any

import httpx2

from api.core.errors import TransientInfraError
from api.schemas import ClaimedJob, HeartbeatResponse, UploadTargets
from api.workspace import (
    WORK_DIR_TTL,
    WORKSPACE_LOCK_SUFFIX,
    AbandonedAttempt,
    remove_workspace,
    run_kernel,
)
from tsdhn.engine import JobKind, SimulationResult

__all__ = [
    "ComputeApi",
    "Credential",
    "EnrollmentRefused",
    "LeaseGone",
    "ReleaseRefused",
    "WorkerRevoked",
    "obtain_credential",
    "run_job",
    "serve",
    "sweep_stale_workspaces",
]

logger = logging.getLogger(__name__)

# The API holds a claim open for up to 20 seconds, so a read waits longer.
HTTP_TIMEOUT = httpx2.Timeout(30.0, read=60.0)
# Docker kills a container 10 seconds after it asks it to stop.
RELEASE_SECONDS = 5.0
RETRY_FIRST_SECONDS = 1.0
RETRY_MAX_SECONDS = 60.0
# An image the release workflow did not register waits for an update; asking
# often changes nothing.
REFUSED_FIRST_SECONDS = 30.0
REFUSED_MAX_SECONDS = 600.0
SWEEP_INTERVAL_SECONDS = 3600.0
# The protocol this image speaks. 2 reports custom points; the API keeps runs
# with points from a worker that sends less (apps/web/src/lib/schema/job.ts).
# 3 names the kinds of job it takes and runs each job alone.
PROTOCOL = 3

# The progress fields the API accepts. The kernel also reports the list of
# outputs at the end, which `complete` carries instead.
_PROGRESS_FIELDS = (
    "step",
    "step_index",
    "total_steps",
    "fraction",
    "calculation",
    "travel_times",
)


class WorkerRevoked(Exception):
    """The API refused this worker's token: it was revoked or never existed."""


class EnrollmentRefused(Exception):
    """The worker has no credential and cannot get one."""


class LeaseGone(Exception):
    """The API answered 409: this worker no longer holds the job."""


class ReleaseRefused(Exception):
    """The API answered 426: it gives runs only to a registered release."""


@dataclass(frozen=True)
class Credential:
    worker_id: str
    name: str
    institution: str
    token: str


def load_credential(path: Path) -> Credential | None:
    try:
        stored = json.loads(path.read_text())
    except FileNotFoundError:
        return None
    return Credential(**stored)


def save_credential(path: Path, credential: Credential) -> None:
    """Write the credential readable by this user only, replacing it atomically."""
    path.parent.mkdir(parents=True, exist_ok=True)
    staged = path.with_name(path.name + ".new")
    fd = os.open(staged, os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as file:
        json.dump(asdict(credential), file)
    staged.replace(path)


async def obtain_credential(
    http: httpx2.AsyncClient, path: Path, *, code: str, name: str
) -> Credential:
    """Return the stored credential, enrolling with `code` when there is none."""
    stored = await asyncio.to_thread(load_credential, path)
    if stored is not None:
        return stored
    if not code:
        raise EnrollmentRefused(
            f"no credential at {path} and TSDHN_ENROLLMENT_CODE is empty. Ask an "
            "operator for an enrollment code."
        )
    response = await _send(http, "POST", "enroll", json={"code": code, "name": name})
    if response.status_code == 403:
        raise EnrollmentRefused(
            "the API refused the enrollment code: it is unknown, used or expired. "
            "Ask an operator for a new one."
        )
    response.raise_for_status()
    credential = Credential(**response.json())
    await asyncio.to_thread(save_credential, path, credential)
    logger.info("enrolled as worker %s for %s", credential.name, credential.institution)
    return credential


async def _send(
    http: httpx2.AsyncClient, method: str, url: str, **kwargs: Any
) -> httpx2.Response:
    """Send one request, turning an unreachable or failing server into a retryable error."""
    try:
        response = await http.request(method, url, **kwargs)
    except httpx2.TransportError as e:
        raise TransientInfraError(f"{method} {url} did not get an answer: {e}") from e
    if response.status_code >= 500:
        raise TransientInfraError(f"{method} {url} answered {response.status_code}")
    return response


class ComputeApi:
    """The worker routes, called with this worker's token."""

    def __init__(
        self,
        http: httpx2.AsyncClient,
        token: str,
        revision: str | None = None,
        kinds: tuple[JobKind, ...] = ("wave",),
    ) -> None:
        self._http = http
        self._auth = {"Authorization": f"Bearer {token}"}
        self._revision = revision
        self._kinds = kinds

    async def _post(self, path: str, body: dict[str, Any]) -> httpx2.Response:
        response = await _send(self._http, "POST", path, json=body, headers=self._auth)
        if response.status_code == 401:
            raise WorkerRevoked(
                "the API refused this worker's token. Delete the credential file "
                "and enroll again with a new code."
            )
        if response.status_code == 409:
            raise LeaseGone(response.json().get("detail", "lease lost"))
        if response.status_code == 426:
            raise ReleaseRefused(response.json().get("detail", "update this worker"))
        response.raise_for_status()
        return response

    async def _job_post(
        self, job: ClaimedJob, action: str, **body: Any
    ) -> httpx2.Response:
        return await self._post(
            f"jobs/{job.job_id}/{action}",
            {"lease_token": str(job.lease_token), **body},
        )

    async def claim(self, host: str) -> ClaimedJob | None:
        response = await self._post(
            "jobs/claim",
            {
                "host": host,
                "protocol": PROTOCOL,
                "revision": self._revision,
                "kinds": list(self._kinds),
            },
        )
        if response.status_code == 204:
            return None
        return ClaimedJob.model_validate(response.json())

    async def heartbeat(self, job: ClaimedJob) -> HeartbeatResponse:
        response = await self._job_post(job, "heartbeat")
        return HeartbeatResponse.model_validate(response.json())

    async def progress(
        self, job: ClaimedJob, message: str, details: dict[str, Any]
    ) -> None:
        fields = {key: details[key] for key in _PROGRESS_FIELDS if key in details}
        await self._job_post(job, "progress", message=message, **fields)

    async def upload(self, job: ClaimedJob, result: SimulationResult) -> list[str]:
        """PUT each `object` output to its presigned URL; return every output name."""
        files = {output.name: output for output in result.outputs.objects()}
        response = await self._job_post(job, "uploads", outputs=list(files))
        for target in UploadTargets.model_validate(response.json()).uploads:
            content = await asyncio.to_thread(files[target.name].path.read_bytes)
            headers = {"Content-Type": target.content_type}
            if target.content_encoding == "gzip":
                content = await asyncio.to_thread(gzip.compress, content, 6)
                headers["Content-Encoding"] = "gzip"
            stored = await _send(
                self._http, "PUT", target.url, content=content, headers=headers
            )
            if stored.status_code >= 300:
                raise TransientInfraError(
                    f"the object store refused {target.name} with {stored.status_code}"
                )
        return list(result.outputs.by_name())

    async def complete(
        self, job: ClaimedJob, result: SimulationResult, outputs: list[str]
    ) -> None:
        # Only a wave job computes arrival times, and the run keeps its source from it.
        wave = (
            {
                "calculation": result.calculation.model_dump(mode="json"),
                "travel_times": result.travel_times.model_dump(mode="json"),
            }
            if result.travel_times is not None
            else {}
        )
        await self._job_post(
            job,
            "complete",
            **wave,
            outputs=outputs,
            documents=await asyncio.to_thread(result.outputs.documents),
        )

    async def release(self, job: ClaimedJob) -> None:
        await self._job_post(job, "release")

    async def fail(self, job: ClaimedJob, error: Exception, *, transient: bool) -> None:
        await self._job_post(
            job,
            "fail",
            error_type=type(error).__name__,
            message=str(error)[:2000],
            transient=transient,
        )


async def run_job(
    api: ComputeApi, job: ClaimedJob, *, jobs_dir: Path, heartbeat_file: Path | None
) -> None:
    """Run one claimed job while a second task keeps its lease.

    The run stops when the lease is lost or an operator cancels the job. Cancelling
    this coroutine is a shutdown, which gives an unfinished job back.
    """
    run = asyncio.create_task(_run(api, job, jobs_dir / str(job.job_id)))
    keep = asyncio.create_task(_keep_lease(api, job, heartbeat_file))
    try:
        await asyncio.wait({run, keep}, return_when=asyncio.FIRST_COMPLETED)
    except asyncio.CancelledError:
        run.cancel()
        await asyncio.wait({run})
        if run.cancelled():
            await _release(api, job)
        raise
    finally:
        for task in (run, keep):
            task.cancel()
        results = await asyncio.gather(run, keep, return_exceptions=True)
    for outcome in results:
        if isinstance(outcome, WorkerRevoked):
            raise outcome
        if isinstance(outcome, Exception):
            logger.error(
                "job %s ended with an unexpected error",
                job.job_id,
                exc_info=outcome,
            )


async def _keep_lease(
    api: ComputeApi, job: ClaimedJob, heartbeat_file: Path | None
) -> None:
    """Heartbeat until the lease is lost or the job is cancelled, then return."""
    while True:
        await asyncio.sleep(job.lease_seconds / 4)
        try:
            answer = await api.heartbeat(job)
        except LeaseGone:
            logger.warning("lost the lease on job %s; stopping it", job.job_id)
            return
        except TransientInfraError as e:
            # The lease allows a few missed beats.
            logger.warning("heartbeat for job %s failed: %s", job.job_id, e)
            continue
        _touch(heartbeat_file)
        if answer.cancel_requested:
            logger.info("job %s was cancelled; stopping it", job.job_id)
            return


async def _run(api: ComputeApi, job: ClaimedJob, work_dir: Path) -> None:
    async def write_progress(message: str, details: dict[str, Any]) -> bool:
        try:
            await api.progress(job, message, details)
        except LeaseGone:
            return False
        except TransientInfraError as e:
            # Progress is for watchers. The heartbeat decides whether the job
            # is still ours.
            logger.warning("progress for job %s was not recorded: %s", job.job_id, e)
        return True

    async def finish(result: SimulationResult) -> None:
        outputs = await api.upload(job, result)
        await api.complete(job, result, outputs)

    try:
        await run_kernel(
            job.input,
            work_dir,
            job=job.kind,
            attempt=job.attempt,
            model=job.model,
            write_progress=write_progress,
            refusal=f"attempt {job.attempt} of job {job.job_id} lost its lease",
            finish=finish,
        )
    except (AbandonedAttempt, LeaseGone) as e:
        # Keep the workspace: the attempt that took over may run here.
        logger.warning("standing down from job %s: %s", job.job_id, e)
        return
    except WorkerRevoked:
        raise
    except Exception as e:
        logger.exception("job %s failed", job.job_id)
        await _report_failure(api, job, e)
        return
    await asyncio.to_thread(remove_workspace, work_dir)


async def _release(api: ComputeApi, job: ClaimedJob) -> None:
    """Give a job back on shutdown. One that cannot be given back waits for its lease."""
    try:
        async with asyncio.timeout(RELEASE_SECONDS):
            await api.release(job)
    except (LeaseGone, WorkerRevoked, TransientInfraError) as e:
        logger.warning("could not give back job %s: %s", job.job_id, e)
    except (TimeoutError, httpx2.HTTPError) as e:
        logger.warning("could not give back job %s: %r", job.job_id, e)
    else:
        logger.info("gave back job %s on shutdown", job.job_id)


async def _report_failure(api: ComputeApi, job: ClaimedJob, error: Exception) -> None:
    """Report a failed run. A report that cannot be sent leaves the lease to lapse."""
    transient = isinstance(error, TransientInfraError)
    try:
        await api.fail(job, error, transient=transient)
    except LeaseGone:
        logger.info("job %s was taken over before its failure was reported", job.job_id)
    except TransientInfraError as e:
        logger.warning(
            "could not report the failure of job %s (%s); its lease will lapse",
            job.job_id,
            e,
        )


def _touch(path: Path | None) -> None:
    if path is not None:
        path.touch()


def sweep_stale_workspaces(jobs_dir: Path, ttl: timedelta = WORK_DIR_TTL) -> int:
    """Remove workspaces untouched for `ttl`, and return how many went.

    A retried job may come back to this worker and resume from its workspace,
    so a workspace is kept until it goes stale. A held one is skipped.
    """
    if not jobs_dir.is_dir():
        return 0
    cutoff = time.time() - ttl.total_seconds()
    removed = 0
    for entry in jobs_dir.iterdir():
        if entry.name.endswith(WORKSPACE_LOCK_SUFFIX) or not entry.is_dir():
            continue
        if entry.stat().st_mtime < cutoff and remove_workspace(entry):
            removed += 1
    return removed


async def _sweep_periodically(jobs_dir: Path) -> None:
    while True:
        try:
            removed = await asyncio.to_thread(sweep_stale_workspaces, jobs_dir)
            if removed:
                logger.info("removed %d stale workspace(s)", removed)
        except OSError:
            logger.exception("sweep of stale workspaces failed")
        await asyncio.sleep(SWEEP_INTERVAL_SECONDS)


async def _serve_jobs(
    api: ComputeApi, *, host: str, jobs_dir: Path, heartbeat_file: Path | None
) -> None:
    """Claim and run jobs one at a time, backing off while the API is unreachable."""
    delay = RETRY_FIRST_SECONDS
    refused = REFUSED_FIRST_SECONDS
    while True:
        try:
            job = await api.claim(host)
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
        _touch(heartbeat_file)
        if job is not None:
            logger.info(
                "running %s job %s (attempt %d)", job.kind, job.job_id, job.attempt
            )
            await run_job(api, job, jobs_dir=jobs_dir, heartbeat_file=heartbeat_file)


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

    Raises `EnrollmentRefused` or `WorkerRevoked` when the worker cannot
    authenticate.
    """
    credential = await obtain_credential(
        http, credential_file, code=enrollment_code, name=name
    )
    api = ComputeApi(http, credential.token, revision, kinds)
    host = socket.gethostname()
    logger.info("remote worker %s serving %d job slot(s)", credential.name, concurrency)
    try:
        async with asyncio.TaskGroup() as group:
            group.create_task(_sweep_periodically(jobs_dir))
            for _ in range(concurrency):
                group.create_task(
                    _serve_jobs(
                        api, host=host, jobs_dir=jobs_dir, heartbeat_file=heartbeat_file
                    )
                )
    except* WorkerRevoked as group_error:
        raise group_error.exceptions[0] from None


def open_client(base_url: str) -> httpx2.AsyncClient:
    return httpx2.AsyncClient(base_url=base_url, timeout=HTTP_TIMEOUT)


def default_name() -> str:
    """The name an operator sees for this worker when none is configured."""
    return socket.gethostname()[:80] or "remote-worker"
