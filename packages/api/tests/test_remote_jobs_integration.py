"""A remote worker runs simulations through the HTTP routes, against PostgreSQL.

Each test drives the worker routes the way a worker does, and reads outcomes
the way their readers do: clients through the job status routes, operators
through rqueue's `Admin`. The broker connects as a provisioned worker role, so
the tests also prove the role's grants cover every route.
"""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import AsyncIterator, Callable
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx2
import pytest
import pytest_asyncio
from memory_bucket import Bucket
from queue_roles import Roles
from rqueue import Queue
from rqueue.admin import Admin

from api import remote_job_routes
from api.core import broker, db
from api.core.settings import COMPUTE_QUEUE_SCHEMA
from api.core.storage import OutputStore
from api.core.tasks import RUN_SIMULATION
from api.main import app
from api.remote_job_routes import Timing
from tsdhn.domain import EarthquakeInput
from tsdhn.engine import OUTPUT_SPECS

pytestmark = pytest.mark.integration

TOKEN = "test-compute-api-token"
ADMIN = {"Authorization": f"Bearer {TOKEN}"}
ORIGIN = datetime(2026, 1, 23, tzinfo=UTC)
INPUT = EarthquakeInput(Mw=8.0, h=10.0, lat0=-20.5, lon0=-70.5, origin=ORIGIN)
REQUIRED = [spec.name for spec in OUTPUT_SPECS if spec.required]
OPTIONAL = next(spec.name for spec in OUTPUT_SPECS if not spec.required)
CALCULATION = {
    "length": 1.0,
    "width": 2.0,
    "dislocation": 3.0,
    "seismic_moment": 4.0,
    "tsunami_warning": "none",
    "distance_to_coast": 5.0,
    "azimuth": 6.0,
    "dip": 7.0,
    "epicenter_location": "0.00/0.00",
    "rectangle_parameters": {},
    "rectangle_corners": [],
}
TRAVEL_TIMES = {
    "arrival_times": {"PORT": (ORIGIN + timedelta(hours=1)).isoformat()},
    "distances": {"PORT": 100.0},
}
RESULT = {"calculation": CALCULATION, "travel_times": TRAVEL_TIMES}

# A claim answers at once and a transient failure is due again at once.
IMMEDIATE = Timing(claim_wait_seconds=0.0, retry_backoff=lambda _attempt: 0.0)
# A claim that waits long enough for any state these tests set up.
WAITING = {"claim_wait_seconds": 10.0, "claim_poll_seconds": 0.01}

UseTiming = Callable[..., None]


@pytest_asyncio.fixture
async def client(
    queue: Queue,
    roles: Roles,
    store: OutputStore,
    bucket: Bucket,
    monkeypatch: pytest.MonkeyPatch,
) -> AsyncIterator[httpx2.AsyncClient]:
    """The API on the test database, its broker connected as the worker role.

    URLs on the object store reach the in-memory bucket.
    """
    monkeypatch.setenv("COMPUTE_API_TOKEN", TOKEN)
    monkeypatch.setattr(remote_job_routes, "output_store", store)
    app.dependency_overrides[remote_job_routes.timing] = lambda: IMMEDIATE
    await broker.open_broker(roles.url(roles.worker))
    try:
        async with httpx2.AsyncClient(
            transport=httpx2.ASGITransport(app=app),
            mounts={"https://storage.test": httpx2.MockTransport(bucket.receive)},
            base_url="http://api",
        ) as http:
            yield http
    finally:
        await broker.close_broker()
        app.dependency_overrides.clear()


@pytest.fixture
def use_timing() -> UseTiming:
    """Set the routes' timing for the calls that follow."""

    def use(**changes: Any) -> None:
        timing = replace(IMMEDIATE, **changes)
        app.dependency_overrides[remote_job_routes.timing] = lambda: timing

    return use


@pytest.fixture
def admin(queue: Queue) -> Admin:
    return Admin(db.get_pool(), schema=COMPUTE_QUEUE_SCHEMA)


async def _enroll(client: httpx2.AsyncClient, name: str = "gpu-01") -> str:
    issued = await client.post(
        "/api/v1/admin/enrollments", json={"institution": "UNMSM"}, headers=ADMIN
    )
    enrolled = await client.post(
        "/api/v1/worker/enroll", json={"code": issued.json()["code"], "name": name}
    )
    assert enrolled.status_code == 201
    return str(enrolled.json()["token"])


async def _submit(client: httpx2.AsyncClient) -> str:
    simulation_id = str(uuid.uuid4())
    created = await client.post(
        "/api/v1/jobs",
        json={
            "simulation_id": simulation_id,
            "input": INPUT.model_dump(mode="json"),
            "model": "legacy",
        },
        headers=ADMIN,
    )
    assert created.status_code == 201
    return simulation_id


async def _status(client: httpx2.AsyncClient, simulation_id: str) -> dict[str, Any]:
    response = await client.get(f"/api/v1/jobs/{simulation_id}", headers=ADMIN)
    assert response.status_code == 200
    body: dict[str, Any] = response.json()
    return body


async def _claim(client: httpx2.AsyncClient, token: str) -> httpx2.Response:
    return await client.post(
        "/api/v1/worker/jobs/claim",
        json={"host": "gpu-01.lab", "image_digest": "sha256:" + "a" * 64},
        headers={"Authorization": f"Bearer {token}"},
    )


async def _claimed(client: httpx2.AsyncClient, token: str) -> dict[str, Any]:
    response = await _claim(client, token)
    assert response.status_code == 200
    body: dict[str, Any] = response.json()
    return body


async def _call(
    client: httpx2.AsyncClient,
    token: str,
    claimed: dict[str, Any],
    action: str,
    **body: Any,
) -> httpx2.Response:
    return await client.post(
        f"/api/v1/worker/jobs/{claimed['job_id']}/{action}",
        json={"lease_token": claimed["lease_token"], **body},
        headers={"Authorization": f"Bearer {token}"},
    )


async def _upload(
    client: httpx2.AsyncClient, token: str, claimed: dict[str, Any], names: list[str]
) -> None:
    """PUT each output to the URL the API presigned for it."""
    response = await _call(client, token, claimed, "uploads", outputs=names)
    assert response.status_code == 200
    for target in response.json()["uploads"]:
        put = await client.put(target["url"], content=b"{}")
        assert put.status_code == 200


async def _finish(
    client: httpx2.AsyncClient, token: str, claimed: dict[str, Any]
) -> httpx2.Response:
    """Upload the required outputs and report the run complete."""
    await _upload(client, token, claimed, REQUIRED)
    return await _call(client, token, claimed, "complete", outputs=REQUIRED, **RESULT)


async def _queue_state(admin: Admin, job_id: str) -> str:
    job = await admin.get_job(uuid.UUID(job_id))
    assert job is not None
    return str(job.state)


@pytest.mark.asyncio
async def test_a_worker_runs_a_simulation_that_clients_then_see_completed(
    client: httpx2.AsyncClient, admin: Admin
) -> None:
    token = await _enroll(client)
    simulation_id = await _submit(client)

    claimed = await _claimed(client, token)
    assert claimed["simulation_id"] == simulation_id
    assert claimed["attempt"] == 1
    assert EarthquakeInput(**claimed["input"]) == INPUT
    assert (await _status(client, simulation_id))["status"] == "running"

    beat = await _call(client, token, claimed, "heartbeat")
    assert beat.status_code == 200
    assert beat.json()["cancel_requested"] is False

    progressed = await _call(
        client,
        token,
        claimed,
        "progress",
        message="Computed travel times",
        step="travel_times",
        step_index=2,
        total_steps=5,
        **RESULT,
    )
    assert progressed.status_code == 204
    running = await _status(client, simulation_id)
    assert running["step"] == "travel_times"
    assert running["calculation"]["dip"] == CALCULATION["dip"]
    assert running["travel_times"]["distances"] == TRAVEL_TIMES["distances"]

    outputs = [*REQUIRED, OPTIONAL]
    await _upload(client, token, claimed, outputs)
    completed = await _call(
        client, token, claimed, "complete", outputs=outputs, **RESULT
    )

    assert completed.status_code == 204
    assert (await _status(client, simulation_id))["status"] == "completed"
    listed = await client.get(f"/api/v1/jobs/{simulation_id}/outputs", headers=ADMIN)
    assert {output["name"] for output in listed.json()["outputs"]} == set(outputs)
    assert await _queue_state(admin, claimed["job_id"]) == "succeeded"


@pytest.mark.asyncio
async def test_a_claim_on_an_empty_queue_answers_no_content(
    client: httpx2.AsyncClient,
) -> None:
    token = await _enroll(client)

    assert (await _claim(client, token)).status_code == 204


@pytest.mark.asyncio
async def test_a_waiting_claim_gets_a_simulation_submitted_during_the_wait(
    client: httpx2.AsyncClient, use_timing: UseTiming
) -> None:
    token = await _enroll(client)
    use_timing(**WAITING)

    waiting = asyncio.create_task(_claim(client, token))
    simulation_id = await _submit(client)
    claimed = await waiting

    assert claimed.status_code == 200
    assert claimed.json()["simulation_id"] == simulation_id


@pytest.mark.asyncio
async def test_a_worker_takes_over_a_job_whose_lease_lapsed(
    client: httpx2.AsyncClient, admin: Admin, use_timing: UseTiming
) -> None:
    """The first worker can no longer touch the job; the second one's result stands."""
    first = await _enroll(client, "gpu-01")
    second = await _enroll(client, "gpu-02")
    simulation_id = await _submit(client)
    use_timing(lease_seconds=0.1)
    lapsed = await _claimed(client, first)

    use_timing(**WAITING)
    taken = await _claimed(client, second)
    assert taken["simulation_id"] == simulation_id
    assert taken["attempt"] == 2

    refused: dict[str, dict[str, Any]] = {
        "heartbeat": {},
        "progress": {"message": "Computing"},
        "uploads": {"outputs": REQUIRED},
        "complete": {"outputs": REQUIRED, **RESULT},
        "fail": {"error_type": "ValueError"},
    }
    for action, body in refused.items():
        response = await _call(client, first, lapsed, action, **body)
        assert response.status_code == 409, action

    assert (await _finish(client, second, taken)).status_code == 204
    assert (await _status(client, simulation_id))["status"] == "completed"
    assert await _queue_state(admin, taken["job_id"]) == "succeeded"


@pytest.mark.asyncio
async def test_a_transient_failure_runs_again_and_a_permanent_one_ends_the_job(
    client: httpx2.AsyncClient, admin: Admin, use_timing: UseTiming
) -> None:
    token = await _enroll(client)
    simulation_id = await _submit(client)
    first = await _claimed(client, token)

    retried = await _call(
        client, token, first, "fail", error_type="TimeoutError", transient=True
    )
    assert retried.status_code == 200
    assert retried.json() == {"will_retry": True}
    assert (await _status(client, simulation_id))["status"] != "failed"

    use_timing(**WAITING)
    second = await _claimed(client, token)
    assert second["simulation_id"] == simulation_id
    assert second["attempt"] == 2

    failed = await _call(client, token, second, "fail", error_type="ValueError")
    assert failed.status_code == 200
    assert failed.json() == {"will_retry": False}
    assert (await _status(client, simulation_id))["status"] == "failed"
    assert await _queue_state(admin, second["job_id"]) == "failed"


@pytest.mark.asyncio
async def test_a_claim_does_not_rerun_a_completed_simulation(
    client: httpx2.AsyncClient, admin: Admin
) -> None:
    """An operator retry of a finished queue job settles it without a new run."""
    token = await _enroll(client)
    simulation_id = await _submit(client)
    claimed = await _claimed(client, token)
    assert (await _finish(client, token, claimed)).status_code == 204

    await admin.retry_job(uuid.UUID(claimed["job_id"]))

    assert (await _claim(client, token)).status_code == 204
    assert await _queue_state(admin, claimed["job_id"]) == "succeeded"
    assert (await _status(client, simulation_id))["status"] == "completed"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "payload",
    [
        pytest.param({"simulation": "unnamed"}, id="no-compute-job"),
        pytest.param({"compute_job_id": str(uuid.uuid4())}, id="unknown-compute-job"),
    ],
)
async def test_a_claim_fails_a_queued_job_it_cannot_run(
    client: httpx2.AsyncClient, queue: Queue, admin: Admin, payload: dict[str, str]
) -> None:
    """A job from a foreign or broken producer is failed, not handed out."""
    token = await _enroll(client)
    async with db.acquire() as conn:
        job = await queue.enqueue(conn, task=RUN_SIMULATION, payload=payload)

    assert (await _claim(client, token)).status_code == 204
    assert await _queue_state(admin, str(job.id)) == "failed"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("caller", "expected"),
    [
        pytest.param("stale-token", 409, id="stale-token"),
        pytest.param("other-worker", 409, id="other-worker"),
        pytest.param("revoked-worker", 401, id="revoked-worker"),
    ],
)
async def test_only_the_worker_holding_the_lease_may_use_it(
    client: httpx2.AsyncClient, caller: str, expected: int
) -> None:
    token = await _enroll(client, "gpu-01")
    other = await _enroll(client, "gpu-02")
    await _submit(client)
    claimed = await _claimed(client, token)

    if caller == "stale-token":
        response = await _call(
            client, token, {**claimed, "lease_token": str(uuid.uuid4())}, "heartbeat"
        )
    elif caller == "other-worker":
        response = await _call(client, other, claimed, "heartbeat")
    else:
        listed = await client.get("/api/v1/admin/remote-workers", headers=ADMIN)
        worker_id = next(
            worker["worker_id"]
            for worker in listed.json()["workers"]
            if worker["name"] == "gpu-01"
        )
        await client.post(
            f"/api/v1/admin/remote-workers/{worker_id}/revoke", headers=ADMIN
        )
        response = await _call(client, token, claimed, "heartbeat")

    assert response.status_code == expected


@pytest.mark.asyncio
async def test_completion_needs_every_required_output_uploaded(
    client: httpx2.AsyncClient,
) -> None:
    token = await _enroll(client)
    simulation_id = await _submit(client)
    claimed = await _claimed(client, token)
    missing, *rest = REQUIRED

    unnamed = await _call(client, token, claimed, "complete", outputs=rest, **RESULT)
    assert unnamed.status_code == 422
    await _upload(client, token, claimed, rest)
    not_uploaded = await _call(
        client, token, claimed, "complete", outputs=REQUIRED, **RESULT
    )
    assert not_uploaded.status_code == 422
    unknown = await _call(client, token, claimed, "uploads", outputs=["secrets"])
    assert unknown.status_code == 422
    assert (await _status(client, simulation_id))["status"] == "running"

    await _upload(client, token, claimed, [missing])
    completed = await _call(
        client, token, claimed, "complete", outputs=REQUIRED, **RESULT
    )
    assert completed.status_code == 204


@pytest.mark.asyncio
async def test_the_routes_are_unavailable_without_a_broker(
    client: httpx2.AsyncClient,
) -> None:
    token = await _enroll(client)
    await broker.close_broker()

    assert (await _claim(client, token)).status_code == 503
