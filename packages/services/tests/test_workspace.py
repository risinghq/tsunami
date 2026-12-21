"""The workspace claim, its removal and the sweep."""

import os
import time
from pathlib import Path
from typing import Any

import pytest

from tsdhn_services.worker import workspace
from tsdhn_services.worker.errors import TransientInfraError

workspace_module: Any = workspace


def test_a_held_workspace_is_refused_until_its_claim_is_released(
    tmp_path: Path,
) -> None:
    """A replacement attempt resuming from checkpoints the holder is still
    writing could read a half-written one and yield a wrong result rather than
    an error."""
    work_dir = tmp_path / "sim"
    work_dir.mkdir()
    claim, _resume = workspace_module.claim_workspace(work_dir, 1)

    with pytest.raises(TransientInfraError, match="still held by an earlier attempt"):
        workspace_module.claim_workspace(work_dir, 2)

    claim.release()
    claim.release()
    claim, resume = workspace_module.claim_workspace(work_dir, 2)
    assert resume is True
    claim.release()


@pytest.mark.parametrize("operation", ["ftruncate", "write"])
def test_claim_closes_fd_when_lock_setup_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, operation: str
) -> None:
    work_dir = tmp_path / "sim"
    original = getattr(workspace_module.os, operation)

    def fail(*_args: Any) -> None:
        raise OSError(f"{operation} failed")

    monkeypatch.setattr(workspace_module.os, operation, fail)
    with pytest.raises(OSError, match=f"{operation} failed"):
        workspace_module.claim_workspace(work_dir, 1)

    # A leaked descriptor would keep its flock and refuse this claim.
    monkeypatch.setattr(workspace_module.os, operation, original)
    workspace_module.claim_workspace(work_dir, 2)[0].release()


def test_a_fresh_workspace_reports_that_there_is_nothing_to_resume(
    tmp_path: Path,
) -> None:
    claim, resume = workspace_module.claim_workspace(tmp_path / "unstarted", 1)
    assert resume is False
    claim.release()
    assert (tmp_path / "unstarted.lock").exists()
    assert not (tmp_path / "unstarted").exists()


def test_removing_a_workspace_takes_its_lock_file_with_it(tmp_path: Path) -> None:
    work_dir = tmp_path / "sim"
    work_dir.mkdir()
    workspace_module.claim_workspace(work_dir, 1)[0].release()

    assert workspace.remove_workspace(work_dir) is True

    assert not work_dir.exists()
    assert not (tmp_path / "sim.lock").exists()
    # Idempotent: the sweep runs over jobs it may already have cleaned.
    assert workspace.remove_workspace(work_dir) is True


def test_a_held_workspace_is_left_for_the_next_sweep(tmp_path: Path) -> None:
    """unlink() drops the directory entry while the holder keeps its lock on the
    orphaned inode, so the next O_CREAT would lock a new inode uncontended and
    two attempts would own the workspace. Removal takes the lock first."""
    work_dir = tmp_path / "sim"
    work_dir.mkdir()
    (work_dir / "checkpoint").write_text("half written", encoding="utf-8")
    claim, _resume = workspace_module.claim_workspace(work_dir, 1)

    assert workspace.remove_workspace(work_dir) is False
    assert work_dir.exists()
    assert (tmp_path / "sim.lock").exists()

    with pytest.raises(TransientInfraError, match="still held by an earlier attempt"):
        workspace_module.claim_workspace(work_dir, 2)

    claim.release()
    assert workspace.remove_workspace(work_dir) is True
    assert not work_dir.exists()


def test_the_sweep_removes_only_stale_workspaces(tmp_path: Path) -> None:
    stale = tmp_path / "stale"
    fresh = tmp_path / "fresh"
    for work_dir in (stale, fresh):
        (work_dir / "out").mkdir(parents=True)
    # A lock file is never taken for a workspace, however old.
    orphan_lock = tmp_path / "gone.lock"
    orphan_lock.touch()
    old = time.time() - workspace.WORK_DIR_TTL.total_seconds() - 60
    os.utime(stale, (old, old))
    os.utime(orphan_lock, (old, old))

    assert workspace.sweep_stale_workspaces(tmp_path) == 1

    assert not stale.exists()
    assert fresh.is_dir()
    assert orphan_lock.exists()


def test_the_sweep_ignores_a_missing_jobs_directory(tmp_path: Path) -> None:
    assert workspace.sweep_stale_workspaces(tmp_path / "absent") == 0
