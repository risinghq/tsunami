"""The remote worker's local housekeeping and its claim call."""

import asyncio
import json
import os
import threading
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

import httpx2
import pytest

from tsdhn.domain import EarthquakeInput
from tsdhn_services.worker.remote_worker import (
    PROTOCOL,
    REFUSED_FIRST_SECONDS,
    ComputeApi,
    ReleaseRefused,
    _serve_jobs,
    run_job,
    sweep_stale_workspaces,
)
from tsdhn_services.worker.schemas import ClaimedJob
from tsdhn_services.worker.workspace import WORK_DIR_TTL


@pytest.mark.asyncio
async def test_a_claim_names_the_protocol_the_commit_and_the_job_kinds() -> None:
    sent: list[dict[str, object]] = []

    def answer(request: httpx2.Request) -> httpx2.Response:
        sent.append(json.loads(request.content))
        return httpx2.Response(204)

    transport = httpx2.MockTransport(answer)
    async with httpx2.AsyncClient(
        transport=transport, base_url="https://api.test/"
    ) as http:
        api = ComputeApi(http, "token", "abc123", ("flood",))
        assert await api.claim("zeus") is None

    assert sent == [
        {
            "host": "zeus",
            "protocol": PROTOCOL,
            "revision": "abc123",
            "kinds": ["flood"],
        }
    ]


@pytest.mark.asyncio
async def test_a_claim_the_api_refuses_for_an_unsigned_image_carries_its_reason() -> (
    None
):
    reason = "This worker runs an image the release workflow did not sign."
    transport = httpx2.MockTransport(
        lambda _: httpx2.Response(426, json={"detail": reason})
    )
    async with httpx2.AsyncClient(
        transport=transport, base_url="https://api.test/"
    ) as http:
        with pytest.raises(ReleaseRefused, match=reason):
            await ComputeApi(http, "token").claim("zeus")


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
        transport=transport, base_url="https://api.test/"
    ) as http:
        running = asyncio.create_task(
            run_job(
                ComputeApi(http, "token"), job, jobs_dir=tmp_path, heartbeat_file=None
            )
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
        transport=transport, base_url="https://api.test/"
    ) as http:
        try:
            await run_job(
                ComputeApi(http, "token"), job, jobs_dir=tmp_path, heartbeat_file=None
            )
        finally:
            stop.set()
        await asyncio.to_thread(unwound.wait)

    assert set(calls) == {f"/jobs/{job.job_id}/heartbeat"}
    assert (tmp_path / str(job.job_id)).is_dir()


class _Stopped(Exception):
    pass


@pytest.mark.asyncio
async def test_a_refused_worker_asks_less_often_until_a_claim_is_accepted(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    answers = iter([426, 426, 204, 426])
    waits: list[float] = []

    async def wait(seconds: float) -> None:
        waits.append(seconds)
        if len(waits) == 3:
            raise _Stopped

    monkeypatch.setattr("tsdhn_services.worker.remote_worker.asyncio.sleep", wait)
    transport = httpx2.MockTransport(
        lambda _: httpx2.Response(next(answers), json={"detail": "unsigned"})
    )
    async with httpx2.AsyncClient(
        transport=transport, base_url="https://api.test/"
    ) as http:
        with pytest.raises(_Stopped):
            await _serve_jobs(
                ComputeApi(http, "token"),
                host="zeus",
                jobs_dir=tmp_path,
                heartbeat_file=None,
            )

    first = REFUSED_FIRST_SECONDS
    assert waits == [first, first * 2, first]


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
