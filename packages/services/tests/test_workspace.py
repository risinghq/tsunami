"""The workspace claim and the kernel thread that writes under it."""

import asyncio
import os
import threading
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from tsdhn.domain import EarthquakeInput
from tsdhn_services.worker import workspace
from tsdhn_services.worker.errors import TransientInfraError

workspace_module: Any = workspace

INPUT = EarthquakeInput(
    Mw=8.0, h=10.0, lat0=-20.5, lon0=-70.5, origin=datetime(2026, 1, 23, tzinfo=UTC)
)


async def _accepted(_message: str, _details: dict[str, Any]) -> bool:
    return True


async def _finish(result: object) -> object:
    return result


def _start(work_dir: Path, write_progress: Any = _accepted) -> asyncio.Task[object]:
    return asyncio.create_task(
        workspace.run_kernel(
            INPUT,
            work_dir,
            job="wave",
            attempt=1,
            model="forecast",
            write_progress=write_progress,
            refusal="attempt 1 lost its lease",
            finish=_finish,
        )
    )


def _release(claim: Any) -> None:
    """Give back both shares, the coroutine's and the kernel's."""
    claim.release()
    claim.release()


async def _claim_once_free(work_dir: Path) -> None:
    for _ in range(100):
        try:
            claim, _resume = workspace_module.claim_workspace(work_dir, 2)
        except TransientInfraError:
            await asyncio.sleep(0.01)
        else:
            _release(claim)
            return
    pytest.fail("the workspace stayed locked")


@pytest.mark.asyncio
async def test_an_abandoned_attempt_stops_writing_from_its_kernel_thread(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    messages: list[str] = []
    entered = threading.Event()
    release = threading.Event()
    finished = threading.Event()
    raised: list[BaseException] = []

    async def record(message: str, _details: dict[str, Any]) -> bool:
        messages.append(message)
        return True

    def run_simulation(*_args: Any, on_progress: Any, **_kwargs: Any) -> object:
        try:
            on_progress("Processing tsunami", {})
            entered.set()
            release.wait(5)
            on_progress("Processing maxola", {})
            return object()
        except BaseException as e:
            raised.append(e)
            raise
        finally:
            finished.set()

    monkeypatch.setattr(workspace_module, "run_simulation", run_simulation)

    task = _start(tmp_path / "sim", record)
    await asyncio.to_thread(entered.wait, 5)

    # Cancelling the coroutine cannot kill the thread underneath it, and that
    # thread still holds a live reference to this loop.
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    release.set()
    await asyncio.to_thread(finished.wait, 5)

    # The write before the cancellation stands. The one after is refused, and
    # the refusal unwinds the kernel.
    assert messages == ["Processing tsunami"]
    assert isinstance(raised[0], workspace.AbandonedAttempt)


@pytest.mark.asyncio
async def test_a_refused_progress_write_stands_the_attempt_down(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    later_steps: list[str] = []

    async def refused(_message: str, _details: dict[str, Any]) -> bool:
        return False

    def run_simulation(*_args: Any, on_progress: Any, **_kwargs: Any) -> object:
        on_progress("Processing tsunami", {})
        later_steps.append("Processing maxola")
        return object()

    monkeypatch.setattr(workspace_module, "run_simulation", run_simulation)

    with pytest.raises(workspace.AbandonedAttempt, match="attempt 1 lost its lease"):
        await _start(tmp_path / "sim", refused)

    assert later_steps == []


@pytest.mark.asyncio
async def test_a_cancelled_attempt_keeps_holding_its_workspace(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The claim is tied to the thread, not to the coroutine.

    Releasing it when the coroutine is cancelled would hand the workspace to a
    replacement attempt while the thread it belongs to is still writing there.
    """
    work_dir = tmp_path / "sim"
    entered = threading.Event()
    release = threading.Event()

    def hang(*_args: Any, **_kwargs: Any) -> object:
        entered.set()
        release.wait(5)
        return object()

    monkeypatch.setattr(workspace_module, "run_simulation", hang)

    task = _start(work_dir)
    await asyncio.to_thread(entered.wait, 5)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    with pytest.raises(TransientInfraError, match="still held by an earlier attempt"):
        workspace_module.claim_workspace(work_dir, 2)

    release.set()
    await _claim_once_free(work_dir)


@pytest.mark.asyncio
async def test_a_cancelled_claim_does_not_strand_the_workspace(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The thread has taken the flock and the coroutine is cancelled before it
    receives the claim. The claim must still be released, or the workspace
    stays locked for the life of the worker process."""
    work_dir = tmp_path / "sim"
    claimed = threading.Event()
    release = threading.Event()
    original = workspace_module.claim_workspace

    def claim_then_pause(current_work_dir: Path, attempt: int) -> Any:
        result = original(current_work_dir, attempt)
        claimed.set()
        release.wait(5)
        return result

    def unreached(*_args: Any, **_kwargs: Any) -> object:
        pytest.fail("the kernel must not run for a claim that was cancelled")

    monkeypatch.setattr(workspace_module, "claim_workspace", claim_then_pause)
    monkeypatch.setattr(workspace_module, "run_simulation", unreached)

    task = _start(work_dir)
    assert await asyncio.to_thread(claimed.wait, 5)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    monkeypatch.setattr(workspace_module, "claim_workspace", original)
    release.set()
    await _claim_once_free(work_dir)


@pytest.mark.asyncio
async def test_a_kernel_cancelled_before_its_thread_starts_never_runs(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def run_simulation(*_args: Any, **_kwargs: Any) -> object:
        pytest.fail("a cancelled kernel must not run")

    monkeypatch.setattr(workspace_module, "run_simulation", run_simulation)

    kernel = workspace_module._Kernel(
        _accepted, "superseded", asyncio.get_running_loop()
    )
    claim, _resume = workspace_module.claim_workspace(tmp_path, 1)

    kernel.cancel(claim)
    result = await asyncio.to_thread(
        kernel.run,
        claim,
        INPUT,
        tmp_path,
        resume=False,
        model="forecast",
        job="wave",
    )
    claim.release()

    assert result is None
    _release(workspace_module.claim_workspace(tmp_path, 2)[0])


def test_a_workspace_held_by_a_live_thread_is_not_resumed(tmp_path: Path) -> None:
    """A kernel thread abandoned mid-step keeps writing into its workspace. A
    replacement attempt resuming from those checkpoints could read a
    half-written one and yield a wrong result rather than an error."""
    work_dir = tmp_path / "sim"
    work_dir.mkdir()
    holding = threading.Event()
    release = threading.Event()

    def zombie() -> None:
        claim, _resume = workspace_module.claim_workspace(work_dir, 1)
        holding.set()
        release.wait(5)
        _release(claim)

    thread = threading.Thread(target=zombie)
    thread.start()
    assert holding.wait(5)

    # flock is held against the open file description, so the replacement is
    # refused even though it is another thread of this same process.
    with pytest.raises(TransientInfraError, match="still held by an earlier attempt"):
        workspace_module.claim_workspace(work_dir, 2)

    release.set()
    thread.join(5)

    claim, resume = workspace_module.claim_workspace(work_dir, 2)
    assert resume is True
    _release(claim)


def test_a_claim_survives_until_its_last_share_is_given_back(tmp_path: Path) -> None:
    """The kernel thread and the upload hold the same claim, one share each, so
    a redelivered attempt cannot write into the workspace during the upload."""
    work_dir = tmp_path / "sim"
    work_dir.mkdir()
    claim, _resume = workspace_module.claim_workspace(work_dir, 1)

    claim.release()
    with pytest.raises(TransientInfraError, match="still held by an earlier attempt"):
        workspace_module.claim_workspace(work_dir, 2)

    claim.release()
    _release(workspace_module.claim_workspace(work_dir, 2)[0])


def test_releasing_a_claim_more_than_twice_is_harmless(tmp_path: Path) -> None:
    work_dir = tmp_path / "sim"
    work_dir.mkdir()
    claim, _resume = workspace_module.claim_workspace(work_dir, 1)
    for _ in range(4):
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
    _release(workspace_module.claim_workspace(work_dir, 2)[0])


def test_a_fresh_workspace_reports_that_there_is_nothing_to_resume(
    tmp_path: Path,
) -> None:
    claim, resume = workspace_module.claim_workspace(tmp_path / "unstarted", 1)
    assert resume is False
    _release(claim)
    assert (tmp_path / "unstarted.lock").exists()
    assert not (tmp_path / "unstarted").exists()


def test_removing_a_workspace_takes_its_lock_file_with_it(tmp_path: Path) -> None:
    work_dir = tmp_path / "sim"
    work_dir.mkdir()
    _release(workspace_module.claim_workspace(work_dir, 1)[0])

    assert workspace.remove_workspace(work_dir) is True

    assert not work_dir.exists()
    assert not (tmp_path / "sim.lock").exists()
    # Idempotent: the sweep runs over jobs it may already have cleaned.
    assert workspace.remove_workspace(work_dir) is True


def test_a_held_workspace_is_left_for_the_next_sweep(tmp_path: Path) -> None:
    """unlink() drops the directory entry while the holder keeps its lock on the
    orphaned inode, so the next O_CREAT would lock a new inode uncontended and
    two threads would own the workspace. Removal takes the lock first."""
    work_dir = tmp_path / "sim"
    work_dir.mkdir()
    (work_dir / "checkpoint").write_text("half written", encoding="utf-8")
    claim, _resume = workspace_module.claim_workspace(work_dir, 1)

    assert workspace.remove_workspace(work_dir) is False
    assert work_dir.exists()
    assert (tmp_path / "sim.lock").exists()

    with pytest.raises(TransientInfraError, match="still held by an earlier attempt"):
        workspace_module.claim_workspace(work_dir, 2)

    _release(claim)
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
