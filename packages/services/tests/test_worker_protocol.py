"""The worker protocol as `tests/data/worker-protocol.json` records it.

The site's tests read the same file: `apps/web/src/lib/server/jobs/worker-api.test.ts`
parses each request with the schema its route uses, and checks that its claim
response has the shape recorded here.
"""

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx2
import pytest

from tsdhn.domain import CalculationResponse, TsunamiTravelResponse
from tsdhn.engine import OutputFile, SimulationOutputs, SimulationResult
from tsdhn.runtime import RuntimeContext
from tsdhn_services.worker.remote_worker import ComputeApi
from tsdhn_services.worker.schemas import ClaimedJob

PROTOCOL = json.loads(
    (Path(__file__).parent / "data" / "worker-protocol.json").read_text("utf-8")
)

_CALCULATION = CalculationResponse(
    length=180.0,
    width=90.0,
    dislocation=5.5,
    seismic_moment=5.0e21,
    tsunami_warning="Genera un tsunami grande",
    distance_to_coast=40.0,
    azimuth=330.0,
    dip=18.0,
    epicenter_location="mar",
    rectangle_parameters={"L1": 180.0, "W1": 90.0},
    rectangle_corners=[{"lat": -12.0, "lon": -77.5}],
)
_TRAVEL_TIMES = TsunamiTravelResponse(
    arrival_times={"Callao": datetime(2026, 12, 1, 12, 5, tzinfo=UTC)},
    distances={"Callao": 60.0},
)


def _result(root: Path) -> SimulationResult:
    files = []
    for name, path, content in (
        ("input", "input.json", '{"Mw": 8.4}'),
        ("travel_times_csv", "travel_times.csv", "port,minutes\n"),
    ):
        (root / path).write_text(content, encoding="utf-8")
        files.append(OutputFile(name, root / path, "application/octet-stream"))
    return SimulationResult(
        calculation=_CALCULATION,
        travel_times=_TRAVEL_TIMES,
        runtime=RuntimeContext(model_dir=root, model_version="test"),
        outputs=SimulationOutputs(root=root, files=tuple(files)),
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
        transport=httpx2.MockTransport(record), base_url="https://api.test/"
    ) as http:
        api = ComputeApi(http, "token", "abc123", ("wave", "flood"))
        job = await api.claim("zeus")
        assert job is not None
        await api.heartbeat(job)
        await api.progress(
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
        result = _result(tmp_path)
        outputs = await api.upload(job, result)
        await api.complete(job, result, outputs)
        await api.fail(job, ValueError("the grid is missing"), transient=False)
        await api.release(job)

    assert sent == PROTOCOL["requests"]


def test_the_recorded_claim_response_is_a_job_the_worker_takes() -> None:
    job = ClaimedJob.model_validate(PROTOCOL["claim_response"])

    assert job.input.Mw == 8.4
