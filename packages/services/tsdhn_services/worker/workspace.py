"""One attempt's simulation workspace, its exclusive claim and its removal.

An exclusive `flock` on the workspace keeps two attempts on one host from
writing it at once.
"""

import contextlib
import fcntl
import logging
import os
import shutil
import time
from datetime import timedelta
from pathlib import Path

from tsdhn_services.worker.errors import TransientInfraError

__all__ = [
    "WORK_DIR_TTL",
    "WorkspaceClaim",
    "claim_workspace",
    "remove_workspace",
    "sweep_stale_workspaces",
]

logger = logging.getLogger(__name__)

# Beside the workspace, not inside it: a fresh run removes the whole directory.
WORKSPACE_LOCK_SUFFIX = ".lock"

WORK_DIR_TTL = timedelta(hours=24)


class WorkspaceClaim:
    """One exclusive `flock` on a workspace. Releasing it twice is harmless."""

    def __init__(self, fd: int) -> None:
        self._fd = fd

    def release(self) -> None:
        fd, self._fd = self._fd, -1
        if fd >= 0:
            os.close(fd)


def _lock_path(work_dir: Path) -> Path:
    return work_dir.with_name(work_dir.name + WORKSPACE_LOCK_SUFFIX)


def claim_workspace(work_dir: Path, attempt: int) -> tuple[WorkspaceClaim, bool]:
    """Take this attempt's exclusive claim on `work_dir` and return whether to resume.

    Never blocks. Raises `TransientInfraError` while another holder has the
    lock, so the job is retried later.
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
