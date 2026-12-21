"""One claimed job, from the kernel's start to the report the site gets.

A job ends on this worker in one of four ways. It completes. It fails, and the
site decides whether a transient failure is retried. Its lease is lost, and the
worker stops without reporting, because another attempt owns the job or another
job of its run failed. Or the worker is shut down, and it gives the job back so
the next worker resumes it at once.
"""

import asyncio
import logging
from pathlib import Path
from typing import Any

import httpx2

from tsdhn.engine import SimulationResult
from tsdhn_services.worker.errors import Failure, KernelFailed, TransientInfraError
from tsdhn_services.worker.kernel import AbandonedAttempt, run_kernel
from tsdhn_services.worker.schemas import ClaimedJob
from tsdhn_services.worker.site import LeaseGone, Site, WorkerRevoked
from tsdhn_services.worker.workspace import remove_workspace

__all__ = ["run_job", "touch_heartbeat"]

logger = logging.getLogger(__name__)

# Docker kills a container 10 seconds after it asks it to stop.
RELEASE_SECONDS = 5.0


async def run_job(
    site: Site, job: ClaimedJob, *, jobs_dir: Path, heartbeat_file: Path | None
) -> None:
    """Run one claimed job while a second task keeps its lease.

    The run stops when the lease is lost. Cancelling this coroutine is a shutdown,
    which gives an unfinished job back.
    """
    run = asyncio.create_task(_run(site, job, jobs_dir / str(job.job_id)))
    keep = asyncio.create_task(_keep_lease(site, job, heartbeat_file))
    try:
        await asyncio.wait({run, keep}, return_when=asyncio.FIRST_COMPLETED)
    except asyncio.CancelledError:
        run.cancel()
        await asyncio.wait({run})
        if run.cancelled():
            await _release(site, job)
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


async def _keep_lease(site: Site, job: ClaimedJob, heartbeat_file: Path | None) -> None:
    """Heartbeat until the lease is lost, then return."""
    while True:
        await asyncio.sleep(job.lease_seconds / 4)
        try:
            await site.heartbeat(job)
        except LeaseGone:
            logger.warning("lost the lease on job %s; stopping it", job.job_id)
            return
        except TransientInfraError as e:
            # The lease allows a few missed beats.
            logger.warning("heartbeat for job %s failed: %s", job.job_id, e)
            continue
        touch_heartbeat(heartbeat_file)


async def _run(site: Site, job: ClaimedJob, work_dir: Path) -> None:
    async def write_progress(message: str, details: dict[str, Any]) -> bool:
        try:
            await site.progress(job, message, details)
        except LeaseGone:
            return False
        except TransientInfraError as e:
            # Progress is for watchers. The heartbeat decides whether the job
            # is still ours.
            logger.warning("progress for job %s was not recorded: %s", job.job_id, e)
        return True

    async def finish(result: SimulationResult) -> None:
        outputs = await site.upload(job, result)
        await site.complete(job, result, outputs)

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
    except KernelFailed as e:
        failure = e.failure
        logger.error("job %s failed\n%s", job.job_id, failure.traceback or e)
        await _report_failure(site, job, failure)
        return
    except Exception as e:
        logger.exception("job %s failed", job.job_id)
        await _report_failure(site, job, Failure.of(e))
        return
    await asyncio.to_thread(remove_workspace, work_dir)


async def _release(site: Site, job: ClaimedJob) -> None:
    """Give a job back on shutdown. One that cannot be given back waits for its lease."""
    try:
        async with asyncio.timeout(RELEASE_SECONDS):
            await site.release(job)
    except (LeaseGone, WorkerRevoked, TransientInfraError) as e:
        logger.warning("could not give back job %s: %s", job.job_id, e)
    except (TimeoutError, httpx2.HTTPError) as e:
        logger.warning("could not give back job %s: %r", job.job_id, e)
    else:
        logger.info("gave back job %s on shutdown", job.job_id)


async def _report_failure(site: Site, job: ClaimedJob, failure: Failure) -> None:
    """Report a failed run. A report that cannot be sent leaves the lease to lapse."""
    try:
        await site.fail(job, failure)
    except LeaseGone:
        logger.info("job %s was taken over before its failure was reported", job.job_id)
    except TransientInfraError as e:
        logger.warning(
            "could not report the failure of job %s (%s); its lease will lapse",
            job.job_id,
            e,
        )


def touch_heartbeat(path: Path | None) -> None:
    """Record that the site answered, for the container's health check."""
    if path is not None:
        path.touch()
