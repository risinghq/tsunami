"""How a worker gets its identity and keeps serving with it."""

import asyncio
import json
import stat
from pathlib import Path
from typing import Any

import httpx2
import pytest

from tsdhn.domain import JobKind
from tsdhn_services.worker.credential import EnrollmentRefused
from tsdhn_services.worker.loop import RETRY_FIRST_SECONDS, claim_jobs, serve
from tsdhn_services.worker.schemas import ClaimedJob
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


NEWER = {"x-tsdhn-release": "new"}


async def _serve_until_it_leaves(
    tmp_path: Path, first_claim: httpx2.Response, *, supervised: bool
) -> bool:
    """Run a worker of commit `old`; whether it left by itself after one claim.

    The site refuses every later claim as revoked, which stops a worker that stayed.
    """
    claims = [first_claim]

    def answer(request: httpx2.Request) -> httpx2.Response:
        if request.url.path == "/enroll":
            return httpx2.Response(200, json=ENROLLED)
        return claims.pop() if claims else httpx2.Response(401)

    async with httpx2.AsyncClient(
        transport=httpx2.MockTransport(answer), base_url="https://site.test/"
    ) as http:
        try:
            await serve(
                http,
                credential_file=tmp_path / "credential.json",
                enrollment_code="one-use",
                name="zeus",
                revision="old",
                kinds=("wave",),
                jobs_dir=tmp_path / "jobs",
                concurrency=1,
                heartbeat_file=None,
                exit_on_update=supervised,
            )
        except WorkerRevoked:
            return False
    return True


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("claim", "supervised", "after", "leaves"),
    [
        pytest.param(httpx2.Response(204, headers=NEWER), True, 0, True, id="newer"),
        pytest.param(
            httpx2.Response(426, json={"detail": "old"}), True, 0, True, id="refused"
        ),
        pytest.param(
            httpx2.Response(204, headers=NEWER), True, 600, False, id="just-started"
        ),
        pytest.param(
            httpx2.Response(204, headers=NEWER), False, 0, False, id="unsupervised"
        ),
        pytest.param(
            httpx2.Response(204, headers={"x-tsdhn-release": "old"}),
            True,
            0,
            False,
            id="current",
        ),
    ],
)
async def test_a_supervised_worker_leaves_for_an_update(
    claim: httpx2.Response,
    supervised: bool,
    after: float,
    leaves: bool,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setattr("tsdhn_services.worker.loop.UPDATE_AFTER_SECONDS", after)

    left = await _serve_until_it_leaves(tmp_path, claim, supervised=supervised)

    assert left is leaves


@pytest.mark.asyncio
async def test_a_worker_finishes_its_job_before_it_leaves_for_an_update(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    finished: list[str] = []

    async def run_job(_site: Site, job: ClaimedJob, **_: object) -> None:
        await asyncio.sleep(0)
        finished.append(str(job.lease_token))

    monkeypatch.setattr("tsdhn_services.worker.loop.UPDATE_AFTER_SECONDS", 0)
    monkeypatch.setattr("tsdhn_services.worker.loop.run_job", run_job)
    protocol = Path(__file__).parent / "data" / "worker-protocol.json"
    claim = json.loads(protocol.read_text("utf-8"))["claim_response"]

    left = await _serve_until_it_leaves(
        tmp_path,
        httpx2.Response(200, headers=NEWER, json=claim),
        supervised=True,
    )

    assert left
    assert finished == [claim["lease_token"]]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("kinds", "concurrency", "slots"),
    [
        pytest.param(
            ("wave", "flood"), 2, {("wave",), ("wave", "flood")}, id="spare-slot"
        ),
        pytest.param(("wave", "flood"), 1, {("wave", "flood")}, id="one-slot"),
        pytest.param(("flood",), 2, {("flood",)}, id="floods-only"),
    ],
)
async def test_a_worker_keeps_a_slot_free_of_floods_for_forecasts(
    kinds: tuple[JobKind, ...],
    concurrency: int,
    slots: set[tuple[str, ...]],
    tmp_path: Path,
) -> None:
    claimed: list[tuple[str, ...]] = []

    def answer(request: httpx2.Request) -> httpx2.Response:
        if request.url.path == "/enroll":
            return httpx2.Response(200, json=ENROLLED)
        claimed.append(tuple(json.loads(request.content)["kinds"]))
        # Every slot has asked by the time two claims share no kinds. A bound
        # turns a slot that never asks into a failed assertion, not a hang.
        done = len(set(claimed)) == len(slots) and len(claimed) >= concurrency
        return httpx2.Response(401 if done or len(claimed) > 50 else 204)

    async with httpx2.AsyncClient(
        transport=httpx2.MockTransport(answer), base_url="https://site.test/"
    ) as http:
        with pytest.raises(WorkerRevoked):
            await serve(
                http,
                credential_file=tmp_path / "credential.json",
                enrollment_code="one-use",
                name="zeus",
                revision=None,
                kinds=kinds,
                jobs_dir=tmp_path / "jobs",
                concurrency=concurrency,
                heartbeat_file=None,
            )

    assert set(claimed) == slots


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
