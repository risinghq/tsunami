"""Queue tasks for simulation runs and worker maintenance.

The kernel thread outlives a cancelled handler, so two fences keep it from
harming the attempt that took over: `compute.jobs.owner_attempt` in the
database and an exclusive `flock` on the workspace.
"""

import asyncio
import contextlib
import fcntl
import logging
import os
import shutil
import threading
import uuid
from collections.abc import Awaitable, Callable, Coroutine
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import asyncpg
from rqueue import (
    Admin,
    CancelJob,
    Job,
    PermanentFailure,
    Queue,
    RetryPolicy,
    TaskContext,
)
from rqueue.models import TERMINAL_STATES

from api.core import db, repository
from api.core.errors import TransientInfraError
from api.core.lifecycle import JOB_ID_RE, JOB_RETENTION, TERMINAL_STATUSES
from api.core.queue import get_queue
from api.core.settings import COMPUTE_QUEUE, JOBS_DIR
from api.core.storage import output_store
from tsdhn.domain import EarthquakeInput, JobStatus, Model
from tsdhn.engine import SimulationResult, run_simulation

__all__ = [
    "MAX_ATTEMPTS",
    "RUN_SIMULATION",
    "TRANSIENT_RETRY",
    "AbandonedAttempt",
    "ProgressWriter",
    "decode_payload",
    "enqueue_simulation",
    "expire_old_outputs",
    "purge_finished_jobs",
    "reconcile_terminal_jobs",
    "register_tasks",
    "remove_workspace",
    "run_heartbeat",
    "run_kernel",
    "run_periodic_expiry",
    "run_periodic_purge",
    "run_periodic_reconcile",
    "run_periodic_sweep",
    "run_simulation_task",
    "sweep_abandoned_work_dirs",
]

logger = logging.getLogger(__name__)

RUN_SIMULATION = "api.run_simulation"


class AbandonedAttempt(Exception):
    """Raised in the kernel thread when its attempt no longer owns the job."""


MAX_ATTEMPTS = 3
TRANSIENT_RETRY = RetryPolicy(
    max_attempts=MAX_ATTEMPTS,
    initial_backoff=15.0,
    multiplier=2.0,
    retry_on=(TransientInfraError,),
)

# A simulation has no meaningful upper bound. Lease recovery reclaims a run
# whose worker died.
RUN_TIMEOUT_SECONDS: float | None = None

# Beside the workspace, not inside it: a fresh run removes the whole directory.
WORKSPACE_LOCK_SUFFIX = ".lock"

WORK_DIR_TTL = timedelta(hours=24)
SWEEP_INTERVAL_SECONDS = 3600.0

# Longer than any write by a worker that lost its lease and reports after
# rqueue failed the row.
RECONCILE_GRACE = timedelta(minutes=5)
RECONCILE_INTERVAL_SECONDS = 60.0

PURGE_INTERVAL_SECONDS = 3600.0

EXPIRY_INTERVAL_SECONDS = 3600.0
# A pass repeats until a query returns fewer than this many jobs.
EXPIRY_BATCH = 100

HEARTBEAT_INTERVAL_SECONDS = 10.0
HEARTBEAT_QUERY_TIMEOUT_SECONDS = 5.0

# Bounds one purge pass. The next pass takes the rest.
PURGE_LIMIT = 10000


def decode_payload(payload: Any) -> uuid.UUID:
    """Turn a queued payload into the compute job id it names.

    Raises for a malformed payload. The error is not transient, so the job
    fails without retries.
    """
    if not isinstance(payload, dict):
        raise ValueError("simulation payload must be a JSON object")
    return repository.as_uuid(str(payload["compute_job_id"]))


async def enqueue_simulation(
    connection: asyncpg.Connection, compute_job_id: uuid.UUID
) -> Job:
    """Queue the task on `connection` so it commits with the job row.

    `dedupe_key` allows one queued job per compute job. `concurrency_key`
    allows one running simulation per compute job.
    """
    return await get_queue().enqueue(
        connection,
        task=RUN_SIMULATION,
        payload={"compute_job_id": str(compute_job_id)},
        dedupe_key=f"simulation:{compute_job_id}",
        on_conflict="return_existing",
        concurrency_key=f"compute-job:{compute_job_id}",
    )


class WorkspaceClaim:
    """One exclusive `flock` on a workspace, closed by whichever holder releases last.

    The kernel thread and the coroutine each hold a share and can end in either
    order.
    """

    def __init__(self, fd: int, shares: int = 2) -> None:
        self._fd = fd
        self._shares = shares
        self._guard = threading.Lock()

    def release(self) -> None:
        """Give back one share. Closing is the last releaser's job."""
        with self._guard:
            self._shares -= 1
            if self._shares > 0:
                return
            fd, self._fd = self._fd, -1
        if fd >= 0:
            os.close(fd)


def _lock_path(work_dir: Path) -> Path:
    return work_dir.with_name(work_dir.name + WORKSPACE_LOCK_SUFFIX)


def claim_workspace(work_dir: Path, attempt: int) -> tuple[WorkspaceClaim, bool]:
    """Take this attempt's exclusive claim on `work_dir` and return whether to resume.

    Raises `TransientInfraError` while another holder has the lock, so rqueue's
    backoff waits for an abandoned kernel thread to unwind.
    """
    lock_path = _lock_path(work_dir)
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(lock_path, os.O_CREAT | os.O_RDWR, 0o600)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as e:
            raise TransientInfraError(
                f"simulation workspace {work_dir.name} is still held by an "
                "earlier attempt"
            ) from e
        os.ftruncate(fd, 0)
        os.write(fd, f"attempt {attempt}\n".encode())
        return WorkspaceClaim(fd), work_dir.exists()
    except BaseException:
        with contextlib.suppress(OSError):
            os.close(fd)
        raise


def _release_unreceived_claim(
    claim_future: asyncio.Future[tuple[WorkspaceClaim, bool]],
) -> None:
    """Release both shares of a claim whose waiter was cancelled before it came."""
    if claim_future.cancelled() or claim_future.exception() is not None:
        return
    claim, _resume = claim_future.result()
    claim.release()
    claim.release()


async def _claim_workspace_safely(
    work_dir: Path, attempt: int
) -> tuple[WorkspaceClaim, bool]:
    """Claim a workspace without leaking the claim when cancelled.

    The thread cannot be stopped once it holds the lock, so it is shielded and
    releases the claim itself when it finishes after cancellation won.
    """
    claim_future = asyncio.create_task(
        asyncio.to_thread(claim_workspace, work_dir, attempt)
    )
    try:
        return await asyncio.shield(claim_future)
    except asyncio.CancelledError:
        claim_future.add_done_callback(_release_unreceived_claim)
        raise


def remove_workspace(work_dir: Path) -> bool:
    """Remove a workspace and its lock unless something still holds the lock.

    The lock is taken before the unlink because unlinking a locked file lets the
    next `O_CREAT` lock a new inode without contention.

    Returns whether the workspace was removed. A refusal is not an error.
    """
    lock_path = _lock_path(work_dir)
    try:
        fd = os.open(lock_path, os.O_CREAT | os.O_RDWR, 0o600)
    except OSError:
        # No lock file exists and none can be created: nothing claimed it.
        shutil.rmtree(work_dir, ignore_errors=True)
        return True
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            logger.info(
                "Workspace %s is still held; leaving it for the next sweep",
                work_dir.name,
            )
            return False
        shutil.rmtree(work_dir, ignore_errors=True)
        with contextlib.suppress(OSError):
            lock_path.unlink()
    finally:
        os.close(fd)
    return True


def _not_owner(attempt: int, compute_job_id: uuid.UUID) -> str:
    return f"attempt {attempt} of compute job {compute_job_id} no longer owns this job"


ProgressWriter = Callable[[str, dict[str, Any]], Coroutine[Any, Any, bool]]
"""Records one progress step for the attempt, returning False once it lost the job."""


class _Kernel:
    """One attempt's kernel thread and the state it shares with the coroutine.

    The workspace claim has two shares, the coroutine's and the kernel's. The
    kernel releases its share on its own thread, so the claim ends when the
    thread stops writing and not when the coroutine stops waiting. When
    cancellation wins before the kernel starts, `cancel` releases that share.
    """

    def __init__(
        self,
        write_progress: ProgressWriter,
        refusal: str,
        loop: asyncio.AbstractEventLoop,
    ) -> None:
        self._write_progress = write_progress
        self._refusal = refusal
        self._loop = loop
        self._abandoned = threading.Event()
        self._guard = threading.Lock()
        self._started = False
        self._cancelled = False

    def run(
        self,
        claim: WorkspaceClaim,
        data: EarthquakeInput,
        work_dir: Path,
        *,
        resume: bool,
        model: Model,
    ) -> Any:
        with self._guard:
            if self._cancelled:
                return None
            self._started = True
        try:
            return run_simulation(
                data, work_dir, resume=resume, model=model, on_progress=self._progress
            )
        finally:
            claim.release()

    def cancel(self, claim: WorkspaceClaim | None) -> None:
        self._abandoned.set()
        with self._guard:
            self._cancelled = True
            started = self._started
        if claim is not None and not started:
            claim.release()

    def _progress(self, message: str, details: dict[str, Any]) -> None:
        """Write one progress step, raising `AbandonedAttempt` once ownership ends.

        Raising unwinds `run_simulation` at a step boundary instead of letting it
        compute a result nobody will read. Blocking on the write makes progress
        durable before the simulation moves on.
        """
        if self._abandoned.is_set():
            raise AbandonedAttempt(self._refusal)
        written: bool = asyncio.run_coroutine_threadsafe(
            self._write_progress(message, details), self._loop
        ).result()
        if not written:
            # The fenced write was refused: a newer attempt owns the job or the
            # job is finished.
            self._abandoned.set()
            raise AbandonedAttempt(self._refusal)


async def run_kernel[T](
    data: EarthquakeInput,
    work_dir: Path,
    *,
    attempt: int,
    model: Model,
    write_progress: ProgressWriter,
    refusal: str,
    finish: Callable[[SimulationResult], Awaitable[T]],
) -> T:
    """Run one attempt's kernel under its workspace claim, then `finish` the result.

    `finish` runs while the claim is still held, because it reads the
    workspace. Cancelling the caller stops the kernel at its next progress
    step. Raises `AbandonedAttempt` when `write_progress` reports the job lost,
    with `refusal` as the message.
    """
    kernel = _Kernel(write_progress, refusal, asyncio.get_running_loop())
    claim: WorkspaceClaim | None = None
    try:
        claim, resume = await _claim_workspace_safely(work_dir, attempt)
        result = await asyncio.to_thread(
            kernel.run, claim, data, work_dir, resume=resume, model=model
        )
        return await finish(result)
    except asyncio.CancelledError:
        # The lease is gone but the kernel thread keeps running, so stop it.
        kernel.cancel(claim)
        raise
    finally:
        if claim is not None:
            claim.release()


async def run_simulation_task(compute_job_id: uuid.UUID, context: TaskContext) -> None:
    """Run one simulation end to end, streaming progress into compute.jobs.

    Raises `CancelJob` when this attempt no longer owns the job.
    """
    async with db.acquire() as conn:
        row = await repository.fetch_by_id(conn, compute_job_id)
    if row is None:
        # No retry can create a missing job.
        raise PermanentFailure(f"Unknown compute job {compute_job_id}")

    simulation_id: uuid.UUID = row["simulation_id"]
    work_dir = JOBS_DIR / str(simulation_id)
    data = EarthquakeInput(**row["input_params"])
    model = row["model"]

    # Decide from the claim, not from `row["status"]`. A completion committed
    # after the SELECT would otherwise be overwritten with `running`.
    async with db.acquire() as conn:
        claimed = await repository.mark_started(
            conn, compute_job_id, simulation_id, context.attempt
        )
    if not claimed:
        await _stand_down(compute_job_id, work_dir, context.attempt)
        return

    async def write_progress(message: str, details: dict[str, Any]) -> bool:
        return await _write_progress(
            compute_job_id, simulation_id, message, details, context.attempt
        )

    async def finish(result: SimulationResult) -> bool:
        async with db.acquire() as conn:
            return await repository.complete_job(conn, row, result, context.attempt)

    try:
        recorded = await run_kernel(
            data,
            work_dir,
            attempt=context.attempt,
            model=model,
            write_progress=write_progress,
            refusal=_not_owner(context.attempt, compute_job_id),
            finish=finish,
        )
    except AbandonedAttempt as e:
        # A refused write means the fence is working. Stop without retrying or
        # recording a failure.
        logger.warning("Standing down attempt %d: %s", context.attempt, e)
        raise CancelJob(str(e)) from e
    except Exception as e:
        # Finalization failures, including object storage outages, are retryable.
        await _record_failure(compute_job_id, simulation_id, e, context)
        raise

    if not recorded:
        # Keep the workspace so the attempt that took over can resume from it.
        raise CancelJob(_not_owner(context.attempt, compute_job_id))

    await _remove_finished_workspace(work_dir, compute_job_id)


async def _remove_finished_workspace(work_dir: Path, compute_job_id: uuid.UUID) -> bool:
    """Remove a finished job's workspace; the periodic sweep reclaims a refusal."""
    removed = await asyncio.to_thread(remove_workspace, work_dir)
    if not removed:
        logger.warning(
            "Workspace %s for compute job %s is still held and was not removed "
            "now; it is left to the periodic sweep to reclaim",
            work_dir.name,
            compute_job_id,
        )
    return removed


async def _stand_down(compute_job_id: uuid.UUID, work_dir: Path, attempt: int) -> None:
    """Finish an attempt whose `mark_started` claim was refused.

    Returns for a redelivery of a completed job and raises `CancelJob`
    otherwise.
    """
    async with db.acquire() as conn:
        current = await repository.fetch_by_id(conn, compute_job_id)

    if current is not None and current["status"] == JobStatus.COMPLETED.value:
        # At-least-once delivery: the result is already durable.
        logger.info(
            "Compute job %s is already completed; skipping redelivered attempt %d",
            compute_job_id,
            attempt,
        )
        await _remove_finished_workspace(work_dir, compute_job_id)
        return

    # A newer attempt owns the row, or reconciliation already failed it.
    logger.warning(
        "Compute job %s is not attempt %d's to run (status %s); standing down",
        compute_job_id,
        attempt,
        current["status"] if current is not None else "unknown",
    )
    raise CancelJob(_not_owner(attempt, compute_job_id))


async def _write_progress(
    compute_job_id: uuid.UUID,
    simulation_id: uuid.UUID,
    message: str,
    details: dict[str, Any],
    attempt: int,
) -> bool:
    async with db.acquire() as conn:
        return await repository.record_progress(
            conn, compute_job_id, simulation_id, message, details, attempt
        )


async def _record_failure(
    compute_job_id: uuid.UUID,
    simulation_id: uuid.UUID,
    exc: Exception,
    context: TaskContext,
) -> None:
    """Persist a failed run using the retry decision rqueue is about to make.

    `context.will_retry` reads the job's own attempt budget, which
    `Admin.retry_job` can raise. The registered `TRANSIENT_RETRY` cannot.
    """
    logger.exception("Simulation failed for compute job %s", compute_job_id)
    try:
        async with db.acquire() as conn:
            await repository.record_failure(
                conn,
                compute_job_id,
                simulation_id,
                type(exc).__name__,
                step=await repository.get_current_step(conn, compute_job_id),
                will_retry=context.will_retry(exc),
                attempt=context.attempt,
            )
    except Exception:
        # A database outage here must not replace the failure being reported.
        logger.exception("Could not record the failure of job %s", compute_job_id)


async def sweep_abandoned_work_dirs() -> None:
    """Delete terminal-job workspaces older than WORK_DIR_TTL."""
    cutoff = datetime.now().astimezone() - WORK_DIR_TTL
    for simulation_id in await repository.list_abandoned_work_dirs(cutoff):
        await asyncio.to_thread(remove_workspace, JOBS_DIR / simulation_id)


async def ensure_output_bucket() -> None:
    """Create the bucket at start, so a backup can tell a deleted bucket from a new one.

    A store that does not answer is logged and left to the first upload, which
    creates the bucket itself.
    """
    try:
        await asyncio.to_thread(output_store.ensure_bucket)
    except TransientInfraError as error:
        logger.warning(
            "%s. Uploads will try again. On a worker host, check that the "
            "private network lets this host open that port.",
            error,
        )


async def expire_old_outputs(retention: timedelta, *, batch: int = EXPIRY_BATCH) -> int:
    """Delete the files of completed jobs older than `retention`, and return the count.

    Files go first, then the manifest is emptied. A pass that dies in between
    leaves a job that still lists keys for deleted objects, and the next pass
    finishes it because deleting nothing is not an error. The reverse order
    would orphan the files with nothing left pointing at them.
    """
    cutoff = datetime.now().astimezone() - retention
    expired = 0
    while True:
        simulation_ids = await repository.list_jobs_with_expired_outputs(cutoff, batch)
        for simulation_id in simulation_ids:
            await asyncio.to_thread(
                output_store.delete_simulation_outputs, simulation_id
            )
            if await repository.mark_outputs_expired(simulation_id):
                expired += 1
        if len(simulation_ids) < batch:
            return expired


async def _eligible_queue_job_ids(
    admin: Admin, compute_pool: asyncpg.Pool, cutoff: datetime
) -> list[uuid.UUID]:
    """Find old queue rows whose compute jobs are terminal.

    This runs on the worker pool because the purger role cannot read
    `compute.jobs`. Rows with an invalid payload, or a missing or non-terminal
    compute row, are skipped.
    """
    # `admin.schema` is validated by rqueue, so interpolating it is safe.
    async with compute_pool.acquire() as connection:
        rows = await connection.fetch(
            f"""
            WITH candidates AS MATERIALIZED (
                SELECT q.id,
                       (q.payload->>'compute_job_id')::uuid AS compute_job_id,
                       q.finished_at
                FROM {admin.schema}.jobs AS q
                WHERE q.queue = $1
                  AND q.state = ANY($2::text[])
                  AND q.finished_at < $3
                  AND q.payload->>'compute_job_id' ~* $4
            )
            SELECT candidates.id
            FROM candidates
            JOIN compute.jobs AS c ON c.id = candidates.compute_job_id
            WHERE c.status = ANY($5::text[])
            ORDER BY candidates.finished_at
            LIMIT $6
            """,  # noqa: S608
            COMPUTE_QUEUE,
            list(TERMINAL_STATES),
            cutoff,
            JOB_ID_RE,
            list(TERMINAL_STATUSES),
            PURGE_LIMIT,
        )
    return [row["id"] for row in rows]


async def _delete_queue_job_ids(
    admin: Admin, job_ids: list[uuid.UUID], cutoff: datetime
) -> int:
    """Delete the prechecked queue rows using the separately scoped role."""
    if not job_ids:
        return 0
    # `admin.schema` is validated by rqueue, so interpolating it is safe.
    async with admin.pool.acquire() as connection:
        # The purger has DELETE on jobs, and the cascade removes queue history.
        removed: int = await connection.fetchval(
            f"""
            WITH removed AS (
                DELETE FROM {admin.schema}.jobs
                WHERE id = ANY($1::uuid[])
                  AND queue = $2
                  AND state = ANY($3::text[])
                  AND finished_at < $4
                RETURNING id
            )
            SELECT count(*)::int FROM removed
            """,  # noqa: S608
            job_ids,
            COMPUTE_QUEUE,
            list(TERMINAL_STATES),
            cutoff,
        )
    return removed


async def purge_finished_jobs(
    admin: Admin, *, compute_pool: asyncpg.Pool | None = None
) -> int:
    """Delete old queue rows whose compute jobs are terminal, and return the count.

    `Admin.purge` cannot express the cross-schema check. Candidates are
    selected on `compute_pool` and deleted on the purger pool behind `admin`.
    A row whose compute job is not terminal stays for reconciliation.
    """
    compute_pool = compute_pool or db.get_pool()
    cutoff = datetime.now(UTC) - JOB_RETENTION
    job_ids = await _eligible_queue_job_ids(admin, compute_pool, cutoff)
    return await _delete_queue_job_ids(admin, job_ids, cutoff)


async def reconcile_terminal_jobs(*, grace: timedelta = RECONCILE_GRACE) -> None:
    """Fail compute jobs that the queue finished without the run reporting.

    See `repository.reconcile_terminal_jobs` for the conditions.
    """
    queue = get_queue()
    reconciled = await repository.reconcile_terminal_jobs(
        queue_schema=queue.schema,
        queue_name=queue.name,
        task=RUN_SIMULATION,
        cutoff=datetime.now().astimezone() - grace,
    )
    for compute_job_id in reconciled:
        logger.warning(
            "compute job %s was terminal in the queue but still unfinished; "
            "status reconciled to failed",
            compute_job_id,
        )


async def _run_periodically(
    description: str,
    run_pass: Callable[[], Awaitable[None]],
    stop: asyncio.Event,
    interval: float,
) -> None:
    """Run one maintenance pass on an interval until `stop` is set.

    These are plain asyncio tasks in the worker process, not `rqueue.Scheduler`
    jobs. Each pass is idempotent, so it needs no occurrence key. A failed pass
    is logged and the loop continues, so a database outage does not end
    maintenance for the life of the process.
    """
    while not stop.is_set():
        try:
            await run_pass()
        except Exception:
            logger.exception("%s failed", description)
        with contextlib.suppress(TimeoutError):
            async with asyncio.timeout(interval):
                await stop.wait()


async def run_periodic_sweep(
    stop: asyncio.Event, *, interval: float = SWEEP_INTERVAL_SECONDS
) -> None:
    """Sweep abandoned workspaces until `stop` is set."""
    await _run_periodically(
        "Sweep of abandoned work directories",
        sweep_abandoned_work_dirs,
        stop,
        interval,
    )


async def run_periodic_reconcile(
    stop: asyncio.Event, *, interval: float = RECONCILE_INTERVAL_SECONDS
) -> None:
    """Reconcile queue-terminal jobs until `stop` is set."""
    await _run_periodically(
        "Reconciliation of queue-terminal jobs",
        reconcile_terminal_jobs,
        stop,
        interval,
    )


async def run_periodic_expiry(
    stop: asyncio.Event,
    *,
    retention: timedelta,
    interval: float = EXPIRY_INTERVAL_SECONDS,
) -> None:
    """Expire old job outputs until `stop` is set."""

    async def expire() -> None:
        expired = await expire_old_outputs(retention)
        if expired:
            logger.info(
                "deleted the output files of %d job(s) finished more than %d days ago",
                expired,
                retention.days,
            )

    await _run_periodically("Expiry of job outputs", expire, stop, interval)


async def run_heartbeat(
    path: Path,
    pool: asyncpg.Pool,
    stop: asyncio.Event,
    *,
    interval: float = HEARTBEAT_INTERVAL_SECONDS,
) -> None:
    """Touch `path` on an interval while the event loop and the database answer.

    A supervisor reads the file's age. A blocked loop, a lost database or a
    dead process all leave it stale.
    """

    async def beat() -> None:
        await pool.fetchval("SELECT 1", timeout=HEARTBEAT_QUERY_TIMEOUT_SECONDS)
        path.touch()

    await _run_periodically("Worker heartbeat", beat, stop, interval)


async def run_periodic_purge(
    admin: Admin,
    stop: asyncio.Event,
    *,
    compute_pool: asyncpg.Pool | None = None,
    interval: float = PURGE_INTERVAL_SECONDS,
) -> None:
    """Purge finished queue rows until ``stop`` is set."""

    async def purge() -> None:
        removed = await purge_finished_jobs(admin, compute_pool=compute_pool)
        if removed:
            logger.info(
                "purged %d finished queue job(s) older than %s",
                removed,
                JOB_RETENTION,
            )

    await _run_periodically(
        "Purge of finished queue jobs",
        purge,
        stop,
        interval,
    )


def register_tasks(queue: Queue) -> Queue:
    """Register the simulation task on `queue` and return the queue.

    The API and the worker both call this. `Queue.build_insert` reads the
    registration to stamp the retry budget and timeout on each row, so an
    unregistered producer would enqueue jobs with the queue's defaults.
    """
    if RUN_SIMULATION not in queue.tasks:
        queue.register(
            name=RUN_SIMULATION,
            handler=run_simulation_task,
            decoder=decode_payload,
            retry=TRANSIENT_RETRY,
            timeout=RUN_TIMEOUT_SECONDS,
        )
    return queue
