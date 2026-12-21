"""The kernel process: stopped at once, and every way it ends is reported.

Each stand-in for the simulation is a module-level function the spawned kernel
imports. It signals the test through files beside its workspace.
"""

import asyncio
import os
import signal
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from finished_run import finished_run

from tsdhn.domain import EarthquakeInput, JobKind
from tsdhn.engine import SimulationResult
from tsdhn_services.worker import kernel
from tsdhn_services.worker.errors import KernelFailed, TransientInfraError
from tsdhn_services.worker.workspace import claim_workspace

SIMULATION = "tsdhn_services.worker.kernel.run_simulation"
TIMEOUT = 30.0
INPUT = EarthquakeInput(
    Mw=8.0, h=10.0, lat0=-20.5, lon0=-70.5, origin=datetime(2026, 1, 23, tzinfo=UTC)
)

type Progress = Callable[[str, dict[str, Any]], None]


def _wait_for(path: Path) -> None:
    deadline = time.monotonic() + TIMEOUT
    while not path.exists():
        if time.monotonic() > deadline:
            raise TimeoutError(f"{path} never appeared")
        time.sleep(0.01)


def _spin(_data: object, work_dir: Path, **_: object) -> None:
    """A compiled loop never returns to Python between progress steps."""
    work_dir.mkdir()
    (work_dir.parent / "pid").write_text(str(os.getpid()), encoding="utf-8")
    while True:
        pass


def _step_twice(
    _data: object, work_dir: Path, *, on_progress: Progress, **_: object
) -> None:
    on_progress("Processing tsunami", {})
    (work_dir.parent / "second step").touch()
    on_progress("Processing maxola", {})


def _exit_3(*_: object, **__: object) -> None:
    os._exit(3)


def _killed(*_: object, **__: object) -> None:
    os.kill(os.getpid(), signal.SIGKILL)


async def _accepted(_step: str, _details: dict[str, Any]) -> bool:
    return True


async def _refused(_step: str, _details: dict[str, Any]) -> bool:
    return False


async def _finish(result: object) -> object:
    return result


def _record_niceness(
    _data: object, work_dir: Path, *, job: str, **_: object
) -> SimulationResult:
    work_dir.mkdir()
    (work_dir.parent / job).write_text(str(os.nice(0)), encoding="utf-8")
    return finished_run(work_dir)


async def _run(
    work_dir: Path, write_progress: kernel.ProgressWriter, job: JobKind = "wave"
) -> object:
    return await kernel.run_kernel(
        INPUT,
        work_dir,
        attempt=1,
        model="forecast",
        job=job,
        write_progress=write_progress,
        refusal="attempt 1 lost its lease",
        finish=_finish,
    )


def _released(work_dir: Path) -> bool:
    try:
        claim, _resume = claim_workspace(work_dir, 2)
    except TransientInfraError:
        return False
    claim.release()
    return True


@pytest.mark.asyncio
async def test_cancelling_an_attempt_kills_its_kernel_mid_computation(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(SIMULATION, _spin)
    work_dir = tmp_path / "sim"

    running = asyncio.create_task(_run(work_dir, _accepted))
    await asyncio.to_thread(_wait_for, tmp_path / "pid")
    pid = int((tmp_path / "pid").read_text(encoding="utf-8"))
    running.cancel()
    with pytest.raises(asyncio.CancelledError):
        await running

    # The kernel was reaped before the claim was given back.
    with pytest.raises(ProcessLookupError):
        os.kill(pid, 0)
    assert _released(work_dir)


@pytest.mark.asyncio
async def test_a_refused_progress_write_stops_the_kernel_before_its_next_step(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(SIMULATION, _step_twice)
    work_dir = tmp_path / "sim"

    with pytest.raises(kernel.AbandonedAttempt, match="attempt 1 lost its lease"):
        await _run(work_dir, _refused)

    assert not (tmp_path / "second step").exists()
    assert _released(work_dir)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("simulate", "how"),
    [
        pytest.param(_exit_3, "exited with code 3", id="exited"),
        pytest.param(_killed, "was killed by SIGKILL", id="killed"),
    ],
)
async def test_a_kernel_that_dies_without_a_result_is_worth_a_retry(
    simulate: Callable[..., None],
    how: str,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setattr(SIMULATION, simulate)

    with pytest.raises(KernelFailed) as failed:
        await _run(tmp_path / "sim", _accepted)

    failure = failed.value.failure
    assert (failure.error_type, failure.transient) == ("KernelExited", True)
    assert failure.message == f"the simulation process {how} before it sent a result"


@pytest.mark.asyncio
async def test_a_flood_kernel_yields_the_cpu_to_a_forecast(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(SIMULATION, _record_niceness)

    await _run(tmp_path / "wave-run", _accepted, "wave")
    await _run(tmp_path / "flood-run", _accepted, "flood")

    wave, flood = (
        int((tmp_path / job).read_text("utf-8")) for job in ("wave", "flood")
    )
    assert flood == wave + kernel.FLOOD_NICENESS
