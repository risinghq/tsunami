"""How a worker asks the site for jobs."""

import json
from pathlib import Path

import httpx2
import pytest

from tsdhn_services.worker.loop import REFUSED_FIRST_SECONDS, claim_jobs
from tsdhn_services.worker.site import PROTOCOL, ReleaseRefused, Site


@pytest.mark.asyncio
async def test_a_claim_names_the_protocol_the_commit_and_the_job_kinds() -> None:
    sent: list[dict[str, object]] = []

    def answer(request: httpx2.Request) -> httpx2.Response:
        sent.append(json.loads(request.content))
        return httpx2.Response(204)

    transport = httpx2.MockTransport(answer)
    async with httpx2.AsyncClient(
        transport=transport, base_url="https://site.test/"
    ) as http:
        site = Site(http, "token", "abc123", ("flood",))
        assert await site.claim("zeus") is None

    assert sent == [
        {
            "host": "zeus",
            "protocol": PROTOCOL,
            "revision": "abc123",
            "kinds": ["flood"],
        }
    ]


@pytest.mark.asyncio
async def test_a_claim_the_site_refuses_for_an_unsigned_image_carries_its_reason() -> (
    None
):
    reason = "This worker runs an image the release workflow did not sign."
    transport = httpx2.MockTransport(
        lambda _: httpx2.Response(426, json={"detail": reason})
    )
    async with httpx2.AsyncClient(
        transport=transport, base_url="https://site.test/"
    ) as http:
        with pytest.raises(ReleaseRefused, match=reason):
            await Site(http, "token").claim("zeus")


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

    monkeypatch.setattr("tsdhn_services.worker.loop.asyncio.sleep", wait)
    transport = httpx2.MockTransport(
        lambda _: httpx2.Response(next(answers), json={"detail": "unsigned"})
    )
    async with httpx2.AsyncClient(
        transport=transport, base_url="https://site.test/"
    ) as http:
        with pytest.raises(_Stopped):
            await claim_jobs(
                Site(http, "token"),
                host="zeus",
                jobs_dir=tmp_path,
                heartbeat_file=None,
            )

    first = REFUSED_FIRST_SECONDS
    assert waits == [first, first * 2, first]
