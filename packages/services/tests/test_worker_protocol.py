"""The worker protocol as `tests/data/worker-protocol.json` records it.

The site's tests read the same file: `apps/web/src/lib/server/jobs/worker-api.test.ts`
parses each request with the schema its route uses, and checks that its claim
response has the shape recorded here.
"""

import json
from pathlib import Path
from typing import Any

import httpx2
import pytest
from finished_run import finished_run

from tsdhn_services.worker.schemas import ClaimedJob
from tsdhn_services.worker.site import Site

PROTOCOL = json.loads(
    (Path(__file__).parent / "data" / "worker-protocol.json").read_text("utf-8")
)


def _answer(request: httpx2.Request) -> httpx2.Response:
    action = request.url.path.rsplit("/", 1)[-1]
    if action == "claim":
        return httpx2.Response(200, json=PROTOCOL["claim_response"])
    if action == "heartbeat":
        return httpx2.Response(
            200, json={"cancel_requested": False, "lease_seconds": 120}
        )
    if action == "uploads":
        return httpx2.Response(200, json={"uploads": []})
    return httpx2.Response(204)


@pytest.mark.asyncio
async def test_the_worker_sends_the_recorded_requests(tmp_path: Path) -> None:
    sent: dict[str, Any] = {}

    def record(request: httpx2.Request) -> httpx2.Response:
        sent[request.url.path.rsplit("/", 1)[-1]] = json.loads(request.content)
        return _answer(request)

    async with httpx2.AsyncClient(
        transport=httpx2.MockTransport(record), base_url="https://site.test/"
    ) as http:
        site = Site(http, "token", "abc123", ("wave", "flood"))
        job = await site.claim("zeus")
        assert job is not None
        await site.heartbeat(job)
        await site.progress(
            job,
            "Simulating",
            {
                "step": "simulate",
                "step_index": 3,
                "total_steps": 6,
                "fraction": 0.5,
                "outputs": ["ignored"],
            },
        )
        result = finished_run(tmp_path)
        outputs = await site.upload(job, result)
        await site.complete(job, result, outputs)
        await site.fail(job, ValueError("the grid is missing"), transient=False)
        await site.release(job)

    assert sent == PROTOCOL["requests"]


def test_the_recorded_claim_response_is_a_job_the_worker_takes() -> None:
    job = ClaimedJob.model_validate(PROTOCOL["claim_response"])

    assert job.input.Mw == 8.4
