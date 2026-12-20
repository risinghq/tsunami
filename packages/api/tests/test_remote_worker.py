"""The remote worker's local housekeeping and its claim call."""

import json
import os
import time
from pathlib import Path

import httpx2
import pytest

from api.remote_worker import (
    PROTOCOL,
    REFUSED_FIRST_SECONDS,
    ComputeApi,
    ReleaseRefused,
    _serve_jobs,
    sweep_stale_workspaces,
)
from api.workspace import WORK_DIR_TTL


@pytest.mark.asyncio
async def test_a_claim_names_the_protocol_the_commit_and_whether_it_floods() -> None:
    sent: list[dict[str, object]] = []

    def answer(request: httpx2.Request) -> httpx2.Response:
        sent.append(json.loads(request.content))
        return httpx2.Response(204)

    transport = httpx2.MockTransport(answer)
    async with httpx2.AsyncClient(
        transport=transport, base_url="https://api.test/"
    ) as http:
        api = ComputeApi(http, "token", "abc123", "only")
        assert await api.claim("zeus") is None

    assert sent == [
        {
            "host": "zeus",
            "protocol": PROTOCOL,
            "revision": "abc123",
            "floods": "only",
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

    monkeypatch.setattr("api.remote_worker.asyncio.sleep", wait)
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
