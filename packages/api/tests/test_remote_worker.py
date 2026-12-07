"""The remote worker's local housekeeping."""

import os
import time
from pathlib import Path

from api.core.tasks import WORK_DIR_TTL
from api.remote_worker import sweep_stale_workspaces


def test_the_sweep_removes_only_stale_workspaces(tmp_path: Path) -> None:
    stale = tmp_path / "stale"
    fresh = tmp_path / "fresh"
    for workspace in (stale, fresh):
        (workspace / "out").mkdir(parents=True)
    # A lock file is never taken for a workspace, however old.
    orphan_lock = tmp_path / "gone.lock"
    orphan_lock.touch()
    old = time.time() - WORK_DIR_TTL.total_seconds() - 60
    os.utime(stale, (old, old))
    os.utime(orphan_lock, (old, old))

    assert sweep_stale_workspaces(tmp_path) == 1

    assert not stale.exists()
    assert fresh.is_dir()
    assert orphan_lock.exists()


def test_the_sweep_ignores_a_missing_jobs_directory(tmp_path: Path) -> None:
    assert sweep_stale_workspaces(tmp_path / "absent") == 0
