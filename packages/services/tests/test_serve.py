"""How a worker gets its identity and keeps serving with it."""

import json
import stat
from pathlib import Path
from typing import Any

import httpx2
import pytest

from tsdhn_services.worker.credential import EnrollmentRefused
from tsdhn_services.worker.loop import RETRY_FIRST_SECONDS, claim_jobs, serve
from tsdhn_services.worker.site import Site, WorkerRevoked

ENROLLED = {
    "worker_id": "w1",
    "name": "zeus",
    "institution": "IGP",
    "token": "kept-token",
}


class _Site:
    """A site that enrolls one worker and refuses its claims as revoked."""

    def __init__(self, enroll: int = 200) -> None:
        self._enroll = enroll
        self.asked: list[tuple[str, str | None, Any]] = []

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        self.asked.append(
            (
                request.url.path,
                request.headers.get("Authorization"),
                json.loads(request.content),
            )
        )
        if request.url.path == "/enroll":
            return httpx2.Response(self._enroll, json=ENROLLED)
        return httpx2.Response(401)

    async def serve(self, tmp_path: Path, *, code: str) -> None:
        async with httpx2.AsyncClient(
            transport=httpx2.MockTransport(self), base_url="https://site.test/"
        ) as http:
            await serve(
                http,
                credential_file=tmp_path / "state" / "credential.json",
                enrollment_code=code,
                name="zeus",
                revision=None,
                kinds=("wave",),
                jobs_dir=tmp_path / "jobs",
                concurrency=1,
                heartbeat_file=None,
            )


@pytest.mark.asyncio
async def test_a_worker_spends_its_code_once_and_a_revoked_one_stops(
    tmp_path: Path,
) -> None:
    site = _Site()

    with pytest.raises(WorkerRevoked):
        await site.serve(tmp_path, code="one-use")
    with pytest.raises(WorkerRevoked):
        await site.serve(tmp_path, code="one-use")

    assert [(path, token) for path, token, _ in site.asked] == [
        ("/enroll", None),
        ("/jobs/claim", "Bearer kept-token"),
        ("/jobs/claim", "Bearer kept-token"),
    ]
    assert site.asked[0][2] == {"code": "one-use", "name": "zeus"}
    # The token lets anyone claim jobs as this worker.
    kept = tmp_path / "state" / "credential.json"
    assert stat.S_IMODE(kept.stat().st_mode) == 0o600


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("code", "reason", "asked"),
    [
        pytest.param("", "TSDHN_ENROLLMENT_CODE is empty", 0, id="no-code"),
        pytest.param("spent", "unknown, used or expired", 1, id="refused-code"),
    ],
)
async def test_a_worker_that_cannot_enroll_says_why_and_keeps_nothing(
    code: str, reason: str, asked: int, tmp_path: Path
) -> None:
    site = _Site(enroll=403)

    with pytest.raises(EnrollmentRefused, match=reason):
        await site.serve(tmp_path, code=code)

    assert len(site.asked) == asked
    assert not (tmp_path / "state").exists()


@pytest.mark.asyncio
async def test_a_worker_backs_off_an_unreachable_site_and_marks_health_when_it_answers(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    alive = tmp_path / "alive"
    waits: list[tuple[float, bool]] = []
    asked = 0

    async def wait(seconds: float) -> None:
        waits.append((seconds, alive.exists()))

    def answer(request: httpx2.Request) -> httpx2.Response:
        nonlocal asked
        asked += 1
        if asked == 1:
            raise httpx2.ConnectError("no route", request=request)
        return httpx2.Response({2: 503, 3: 204, 4: 503}.get(asked, 401))

    monkeypatch.setattr("tsdhn_services.worker.loop.asyncio.sleep", wait)
    async with httpx2.AsyncClient(
        transport=httpx2.MockTransport(answer), base_url="https://site.test/"
    ) as http:
        with pytest.raises(WorkerRevoked):
            await claim_jobs(
                Site(http, "token"),
                host="zeus",
                jobs_dir=tmp_path,
                heartbeat_file=alive,
            )

    first = RETRY_FIRST_SECONDS
    assert waits == [(first, False), (first * 2, False), (first, True)]
