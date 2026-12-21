"""One attempt's simulation workspace and the kernel thread that writes it.

The kernel thread outlives a cancelled attempt, so an exclusive `flock` on the
workspace keeps it from harming the attempt that took over.
"""

import asyncio
import contextlib
import fcntl
import logging
import os
import shutil
import threading
import time
from collections.abc import Awaitable, Callable, Coroutine
from datetime import timedelta
from pathlib import Path
from typing import Any

from tsdhn.domain import EarthquakeInput, Model
from tsdhn.engine import JobKind, SimulationResult, run_simulation
from tsdhn_services.worker.errors import TransientInfraError

__all__ = [
    "WORK_DIR_TTL",
    "AbandonedAttempt",
    "ProgressWriter",
    "remove_workspace",
    "run_kernel",
    "sweep_stale_workspaces",
]

logger = logging.getLogger(__name__)


class AbandonedAttempt(Exception):
    """Raised in the kernel thread when its attempt no longer owns the job."""


# Beside the workspace, not inside it: a fresh run removes the whole directory.
WORKSPACE_LOCK_SUFFIX = ".lock"

WORK_DIR_TTL = timedelta(hours=24)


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

    Raises `TransientInfraError` while another holder has the lock, so the job
    is retried after an abandoned kernel thread unwinds.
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
        job: JobKind,
    ) -> Any:
        with self._guard:
            if self._cancelled:
                return None
            self._started = True
        try:
            return run_simulation(
                data,
                work_dir,
                resume=resume,
                model=model,
                job=job,
                on_progress=self._progress,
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
    job: JobKind,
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
            kernel.run, claim, data, work_dir, resume=resume, model=model, job=job
        )
        return await finish(result)
    except asyncio.CancelledError:
        # The lease is gone but the kernel thread keeps running, so stop it.
        kernel.cancel(claim)
        raise
    finally:
        if claim is not None:
            claim.release()
