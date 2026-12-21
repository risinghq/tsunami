"""How a claimed job ends on this worker."""

import asyncio
import gzip
import json
import threading
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

import httpx2
import pytest
from finished_run import TRAVEL_TIMES_CSV, finished_run

from tsdhn.domain import EarthquakeInput
from tsdhn.engine import SimulationResult
from tsdhn_services.worker.errors import TransientInfraError
from tsdhn_services.worker.job import run_job
from tsdhn_services.worker.schemas import ClaimedJob
from tsdhn_services.worker.site import Site, WorkerRevoked


def _job(lease_seconds: float) -> ClaimedJob:
    return ClaimedJob(
        job_id=uuid4(),
        kind="wave",
        lease_token=uuid4(),
        attempt=1,
        lease_seconds=lease_seconds,
        model="forecast",
        input=EarthquakeInput(
            Mw=8.4,
            h=25,
            lat0=-12.1,
            lon0=-77.2,
            origin=datetime(2026, 1, 23, tzinfo=UTC),
        ),
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "status",
    [
        pytest.param(204, id="given-back"),
        pytest.param(404, id="a-site-without-the-route"),
        pytest.param(503, id="a-site-that-is-down"),
    ],
)
async def test_a_worker_that_shuts_down_gives_its_job_back_and_keeps_the_workspace(
    status: int, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    computing, stop = threading.Event(), threading.Event()

    def simulate(_data: object, work_dir: Path, **_: object) -> None:
        work_dir.mkdir()
        computing.set()
        stop.wait()

    monkeypatch.setattr("tsdhn_services.worker.workspace.run_simulation", simulate)
    job = _job(lease_seconds=120)
    calls: list[tuple[str, object]] = []

    def answer(request: httpx2.Request) -> httpx2.Response:
        calls.append((request.url.path, json.loads(request.content)))
        return httpx2.Response(status)

    transport = httpx2.MockTransport(answer)
    async with httpx2.AsyncClient(
        transport=transport, base_url="https://site.test/"
    ) as http:
        running = asyncio.create_task(
            run_job(Site(http, "token"), job, jobs_dir=tmp_path, heartbeat_file=None)
        )
        try:
            await asyncio.to_thread(computing.wait)
            running.cancel()
            with pytest.raises(asyncio.CancelledError):
                await running
        finally:
            stop.set()

    assert calls == [
        (f"/jobs/{job.job_id}/release", {"lease_token": str(job.lease_token)})
    ]
    assert (tmp_path / str(job.job_id)).is_dir()


@pytest.mark.asyncio
async def test_a_worker_stops_a_job_whose_lease_it_lost(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    computing, stop, unwound = threading.Event(), threading.Event(), threading.Event()

    def simulate(
        _data: object,
        work_dir: Path,
        *,
        on_progress: Callable[[str, dict[str, Any]], None],
        **_: object,
    ) -> None:
        work_dir.mkdir()
        computing.set()
        stop.wait()
        try:
            on_progress("next step", {})
        finally:
            unwound.set()

    monkeypatch.setattr("tsdhn_services.worker.workspace.run_simulation", simulate)
    job = _job(lease_seconds=0.04)
    calls: list[str] = []

    def answer(request: httpx2.Request) -> httpx2.Response:
        calls.append(request.url.path)
        return httpx2.Response(409 if computing.is_set() else 204, json={})

    transport = httpx2.MockTransport(answer)
    async with httpx2.AsyncClient(
        transport=transport, base_url="https://site.test/"
    ) as http:
        try:
            await run_job(
                Site(http, "token"), job, jobs_dir=tmp_path, heartbeat_file=None
            )
        finally:
            stop.set()
        await asyncio.to_thread(unwound.wait)

    assert set(calls) == {f"/jobs/{job.job_id}/heartbeat"}
    assert (tmp_path / str(job.job_id)).is_dir()


type _Answers = dict[str, httpx2.Response]


async def _run_to_the_end(
    answers: _Answers,
    *,
    tmp_path: Path,
    lease_seconds: float = 120,
    heartbeat_file: Path | None = None,
) -> tuple[list[tuple[str, Any]], bool]:
    """Run a job on a site that answers each action as told, 204 by default.

    Returns the site's calls and whether the workspace was kept.
    """
    job = _job(lease_seconds)
    calls: list[tuple[str, Any]] = []

    def answer(request: httpx2.Request) -> httpx2.Response:
        action = request.url.path.rsplit("/", 1)[-1]
        body = request.content
        calls.append((action, body if request.method == "PUT" else json.loads(body)))
        return answers.get(action, httpx2.Response(204))

    transport = httpx2.MockTransport(answer)
    async with httpx2.AsyncClient(
        transport=transport, base_url="https://site.test/"
    ) as http:
        try:
            await run_job(
                Site(http, "token"),
                job,
                jobs_dir=tmp_path,
                heartbeat_file=heartbeat_file,
            )
        finally:
            kept = (tmp_path / str(job.job_id)).is_dir()
    return calls, kept


def _finish(
    _data: object,
    work_dir: Path,
    *,
    on_progress: Callable[[str, dict[str, Any]], None],
    **_: object,
) -> SimulationResult:
    work_dir.mkdir()
    on_progress("Simulating", {"step": "simulate"})
    return finished_run(work_dir)


def _presigned(encoding: str | None) -> httpx2.Response:
    target = {
        "name": "travel_times_csv",
        "url": "https://store.test/stored",
        "content_type": "text/csv",
        "content_encoding": encoding,
        "expires_at": "2026-12-01T13:00:00Z",
    }
    return httpx2.Response(200, json={"uploads": [target]})


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("encoding", "decode"),
    [
        pytest.param("gzip", gzip.decompress, id="compressed"),
        pytest.param(None, bytes, id="as-it-is"),
    ],
)
async def test_a_finished_job_stores_its_files_then_completes_and_frees_the_disk(
    encoding: str | None,
    decode: Callable[[bytes], bytes],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setattr("tsdhn_services.worker.workspace.run_simulation", _finish)

    calls, kept = await _run_to_the_end(
        {"uploads": _presigned(encoding)}, tmp_path=tmp_path
    )

    assert [action for action, _ in calls] == [
        "progress",
        "uploads",
        "stored",
        "complete",
    ]
    assert decode(calls[2][1]) == TRAVEL_TIMES_CSV.encode()
    assert calls[3][1]["outputs"] == ["input", "travel_times_csv"]
    assert not kept


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("answers", "actions"),
    [
        pytest.param(
            {"progress": httpx2.Response(503)},
            ["progress", "uploads", "complete"],
            id="unreachable-for-progress",
        ),
        pytest.param(
            {"progress": httpx2.Response(409, json={})},
            ["progress"],
            id="lease-lost-at-progress",
        ),
        pytest.param(
            {"complete": httpx2.Response(409, json={})},
            ["progress", "uploads", "complete"],
            id="lease-lost-at-completion",
        ),
    ],
)
async def test_a_job_outlives_an_unrecorded_progress_and_not_a_lost_lease(
    answers: _Answers,
    actions: list[str],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setattr("tsdhn_services.worker.workspace.run_simulation", _finish)
    answers = {"uploads": httpx2.Response(200, json={"uploads": []}), **answers}

    calls, kept = await _run_to_the_end(answers, tmp_path=tmp_path)

    assert [action for action, _ in calls] == actions
    # The attempt that took the job over may run in this workspace.
    assert kept == (409 in {answer.status_code for answer in answers.values()})


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "report",
    [
        pytest.param(204, id="reported"),
        pytest.param(409, id="taken-over-first"),
        pytest.param(503, id="site-down"),
    ],
)
async def test_a_kernel_error_is_reported_once_as_permanent(
    report: int, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def simulate(*_: object, **__: object) -> None:
        raise ValueError("the grid is missing")

    monkeypatch.setattr("tsdhn_services.worker.workspace.run_simulation", simulate)

    calls, _ = await _run_to_the_end(
        {"fail": httpx2.Response(report, json={})}, tmp_path=tmp_path
    )

    [(action, body)] = calls
    assert action == "fail"
    assert (body["error_type"], body["message"], body["transient"]) == (
        "ValueError",
        "the grid is missing",
        False,
    )
    assert body["traceback"].startswith("Traceback (most recent call last)")
    assert body["traceback"].endswith("ValueError: the grid is missing\n")


@pytest.mark.asyncio
async def test_a_refused_upload_is_reported_as_worth_a_retry(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr("tsdhn_services.worker.workspace.run_simulation", _finish)

    calls, kept = await _run_to_the_end(
        {"uploads": _presigned(None), "stored": httpx2.Response(403)},
        tmp_path=tmp_path,
    )

    action, body = calls[-1]
    assert action == "fail"
    assert body["transient"] is True
    assert "travel_times_csv with 403" in body["message"]
    assert kept


@pytest.mark.asyncio
async def test_a_revoked_worker_stops_instead_of_reporting_a_failed_job(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr("tsdhn_services.worker.workspace.run_simulation", _finish)

    with pytest.raises(WorkerRevoked):
        await _run_to_the_end({"progress": httpx2.Response(401)}, tmp_path=tmp_path)


@pytest.mark.asyncio
async def test_a_missed_heartbeat_keeps_the_job_and_only_an_answered_one_marks_health(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    alive = tmp_path / "alive"
    healthy_after: list[tuple[int, bool]] = []
    answered = threading.Event()

    async def heartbeat(_site: Site, _job: ClaimedJob) -> None:
        healthy_after.append((len(healthy_after), alive.exists()))
        if len(healthy_after) == 1:
            raise TransientInfraError("no answer")
        if len(healthy_after) == 3:
            answered.set()

    def simulate(
        data: object,
        work_dir: Path,
        *,
        on_progress: Callable[[str, dict[str, Any]], None],
        **_: object,
    ) -> SimulationResult:
        answered.wait()
        return _finish(data, work_dir, on_progress=on_progress)

    monkeypatch.setattr("tsdhn_services.worker.workspace.run_simulation", simulate)
    monkeypatch.setattr(Site, "heartbeat", heartbeat)

    calls, _ = await _run_to_the_end(
        {"uploads": httpx2.Response(200, json={"uploads": []})},
        tmp_path=tmp_path,
        lease_seconds=0.04,
        heartbeat_file=alive,
    )

    assert healthy_after[:3] == [(0, False), (1, False), (2, True)]
    assert calls[-1][0] == "complete"
