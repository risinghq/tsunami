"""A remote worker runs a simulation through the HTTP routes, against PostgreSQL.

The broker connects as a provisioned worker role, so these tests also prove the
role's grants cover every route.
"""

from __future__ import annotations

import json
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx2
import pytest
import pytest_asyncio
from memory_bucket import Bucket
from queue_roles import Roles
from rqueue import Queue

from api import remote_job_routes
from api.core import broker, db, repository
from api.core.settings import COMPUTE_QUEUE_SCHEMA
from api.core.storage import OutputStore
from api.core.tasks import RUN_SIMULATION, enqueue_simulation
from api.main import app
from tsdhn.domain import EarthquakeInput
from tsdhn.engine import OUTPUT_SPECS

pytestmark = pytest.mark.integration

TOKEN = "test-compute-api-token"
ADMIN = {"Authorization": f"Bearer {TOKEN}"}
ORIGIN = datetime(2026, 1, 23, tzinfo=UTC)
INPUT = EarthquakeInput(Mw=8.0, h=10.0, lat0=-20.5, lon0=-70.5, origin=ORIGIN)
REQUIRED = [spec.name for spec in OUTPUT_SPECS if spec.required]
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


@pytest_asyncio.fixture
async def client(
    queue: Queue,
    roles: Roles,
    store: OutputStore,
    monkeypatch: pytest.MonkeyPatch,
) -> AsyncIterator[httpx2.AsyncClient]:
    """The API on the test database, its broker connected as the worker role."""
    monkeypatch.setenv("COMPUTE_API_TOKEN", TOKEN)
    monkeypatch.setattr(remote_job_routes, "output_store", store)
    monkeypatch.setattr(remote_job_routes, "CLAIM_WAIT_SECONDS", 0.0)
    await broker.open_broker(roles.url(roles.worker))
    transport = httpx2.ASGITransport(app=app)
    try:
        async with httpx2.AsyncClient(
            transport=transport, base_url="http://api"
        ) as http:
            yield http
    finally:
        await broker.close_broker()


async def _worker_token(client: httpx2.AsyncClient, name: str = "gpu-01") -> str:
    issued = await client.post(
        "/api/v1/admin/enrollments", json={"institution": "UNMSM"}, headers=ADMIN
    )
    enrolled = await client.post(
        "/api/v1/worker/enroll", json={"code": issued.json()["code"], "name": name}
    )
    assert enrolled.status_code == 201
    return str(enrolled.json()["token"])


def _bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def _submit() -> uuid.UUID:
    simulation_id = str(uuid.uuid4())
    await repository.create_or_get_job(
        data=INPUT,
        simulation_id=simulation_id,
        defer=enqueue_simulation,
        model="legacy",
    )
    return uuid.UUID(simulation_id)


async def _claim(client: httpx2.AsyncClient, token: str) -> httpx2.Response:
    return await client.post(
        "/api/v1/worker/jobs/claim",
        json={"host": "gpu-01.lab", "image_digest": "sha256:" + "a" * 64},
        headers=_bearer(token),
    )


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
        headers=_bearer(token),
    )


async def _job(simulation_id: uuid.UUID) -> Any:
    async with db.acquire() as conn:
        return await conn.fetchrow(
            "SELECT * FROM compute.jobs WHERE simulation_id = $1", simulation_id
        )


async def _queue_state(job_id: str) -> str:
    async with db.acquire() as conn:
        state: str = await conn.fetchval(
            f"SELECT state FROM {COMPUTE_QUEUE_SCHEMA}.jobs WHERE id = $1",  # noqa: S608
            uuid.UUID(job_id),
        )
    return state


async def _upload(
    client: httpx2.AsyncClient,
    token: str,
    claimed: dict[str, Any],
    bucket: Bucket,
    names: list[str],
) -> None:
    """Presign each output and store it the way the worker's PUT would."""
    response = await _call(client, token, claimed, "uploads", outputs=names)
    assert response.status_code == 200
    for target in response.json()["uploads"]:
        key = target["url"].split("tsdhn-results/", 1)[1].split("?", 1)[0]
        bucket.objects[key] = b"{}"


@pytest.mark.asyncio
async def test_a_remote_worker_runs_a_job_to_completion(
    client: httpx2.AsyncClient, bucket: Bucket
) -> None:
    token = await _worker_token(client)
    simulation_id = await _submit()

    claimed_response = await _claim(client, token)
    assert claimed_response.status_code == 200
    claimed = claimed_response.json()
    assert claimed["simulation_id"] == str(simulation_id)
    assert claimed["attempt"] == 1
    assert claimed["input"]["Mw"] == 8.0
    running = await _job(simulation_id)
    assert running["status"] == "running"
    assert running["remote_worker_id"] is not None

    beat = await _call(client, token, claimed, "heartbeat")
    assert beat.status_code == 200
    assert beat.json()["cancel_requested"] is False

    progressed = await _call(
        client,
        token,
        claimed,
        "progress",
        message="Computing travel times",
        step="travel_times",
        step_index=2,
        total_steps=5,
    )
    assert progressed.status_code == 204
    assert (await _job(simulation_id))["step"] == "travel_times"

    await _upload(client, token, claimed, bucket, [*REQUIRED, "mareogram"])
    completed = await _call(
        client,
        token,
        claimed,
        "complete",
        calculation=CALCULATION,
        travel_times=TRAVEL_TIMES,
        outputs=[*REQUIRED, "mareogram"],
    )

    assert completed.status_code == 204
    finished = await _job(simulation_id)
    assert finished["status"] == "completed"
    assert await _queue_state(claimed["job_id"]) == "succeeded"
    manifest = json.loads(bucket.objects[f"simulations/{simulation_id}/metadata.json"])
    assert "mareogram" in {output["name"] for output in manifest["outputs"]}


@pytest.mark.asyncio
async def test_an_empty_queue_answers_no_content_after_the_wait(
    client: httpx2.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(remote_job_routes, "CLAIM_WAIT_SECONDS", 0.05)
    monkeypatch.setattr(remote_job_routes, "_CLAIM_POLL_SECONDS", 0.01)
    token = await _worker_token(client)

    assert (await _claim(client, token)).status_code == 204


@pytest.mark.asyncio
async def test_a_claim_fails_a_job_that_names_no_compute_job(
    client: httpx2.AsyncClient, queue: Queue
) -> None:
    token = await _worker_token(client)
    async with db.acquire() as conn:
        broken = await queue.enqueue(conn, task=RUN_SIMULATION, payload={"x": 1})
        unknown = await queue.enqueue(
            conn, task=RUN_SIMULATION, payload={"compute_job_id": str(uuid.uuid4())}
        )

    assert (await _claim(client, token)).status_code == 204
    assert (await _claim(client, token)).status_code == 204
    assert await _queue_state(str(broken.id)) == "failed"
    assert await _queue_state(str(unknown.id)) == "failed"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("row_change", "queue_state"),
    [
        ("status = 'completed'", "succeeded"),
        ("owner_attempt = 5", "cancelled"),
    ],
)
async def test_a_claim_stands_down_from_a_job_it_may_not_run(
    client: httpx2.AsyncClient, row_change: str, queue_state: str
) -> None:
    """A redelivered completed job succeeds again; one a newer attempt owns is cancelled."""
    token = await _worker_token(client)
    simulation_id = await _submit()
    async with db.acquire() as conn:
        await conn.execute(
            f"UPDATE compute.jobs SET {row_change} WHERE simulation_id = $1",  # noqa: S608
            simulation_id,
        )
        job_id = await conn.fetchval(
            f"SELECT id FROM {COMPUTE_QUEUE_SCHEMA}.jobs"  # noqa: S608
        )

    assert (await _claim(client, token)).status_code == 204
    assert await _queue_state(str(job_id)) == queue_state


@pytest.mark.asyncio
async def test_progress_publishes_the_results_a_worker_reports(
    client: httpx2.AsyncClient,
) -> None:
    token = await _worker_token(client)
    simulation_id = await _submit()
    claimed = (await _claim(client, token)).json()

    progressed = await _call(
        client,
        token,
        claimed,
        "progress",
        message="Computed travel times",
        calculation=CALCULATION,
        travel_times=TRAVEL_TIMES,
    )

    assert progressed.status_code == 204
    job = await _job(simulation_id)
    assert json.loads(job["calculation"])["dip"] == 7.0
    assert json.loads(job["travel_times"])["distances"] == {"PORT": 100.0}


@pytest.mark.asyncio
async def test_an_attempt_that_lost_its_job_row_is_refused_and_cancelled(
    client: httpx2.AsyncClient, bucket: Bucket
) -> None:
    token = await _worker_token(client)
    simulation_id = await _submit()
    claimed = (await _claim(client, token)).json()
    async with db.acquire() as conn:
        await conn.execute(
            "UPDATE compute.jobs SET owner_attempt = 5 WHERE simulation_id = $1",
            simulation_id,
        )

    progressed = await _call(client, token, claimed, "progress", message="Computing")
    assert progressed.status_code == 409

    await _upload(client, token, claimed, bucket, REQUIRED)
    completed = await _call(
        client,
        token,
        claimed,
        "complete",
        calculation=CALCULATION,
        travel_times=TRAVEL_TIMES,
        outputs=REQUIRED,
    )
    assert completed.status_code == 409
    assert await _queue_state(claimed["job_id"]) == "cancelled"
    assert (await _job(simulation_id))["status"] == "running"


@pytest.mark.asyncio
async def test_a_transient_failure_is_retried_and_a_permanent_one_is_not(
    client: httpx2.AsyncClient,
) -> None:
    token = await _worker_token(client)
    simulation_id = await _submit()
    first = (await _claim(client, token)).json()

    retried = await _call(
        client, token, first, "fail", error_type="TimeoutError", transient=True
    )
    assert retried.status_code == 200
    assert retried.json() == {"will_retry": True}
    assert await _queue_state(first["job_id"]) == "pending"

    async with db.acquire() as conn:
        await conn.execute(
            f"UPDATE {COMPUTE_QUEUE_SCHEMA}.jobs SET scheduled_at = now() WHERE id = $1",  # noqa: S608
            uuid.UUID(first["job_id"]),
        )
    second = (await _claim(client, token)).json()
    assert second["attempt"] == 2

    failed = await _call(client, token, second, "fail", error_type="ValueError")
    assert failed.json() == {"will_retry": False}
    assert await _queue_state(second["job_id"]) == "failed"
    job = await _job(simulation_id)
    assert job["status"] == "failed"
    assert "ValueError" in job["error"]


@pytest.mark.asyncio
async def test_a_stale_token_or_another_workers_call_is_refused(
    client: httpx2.AsyncClient,
) -> None:
    token = await _worker_token(client)
    other = await _worker_token(client, name="gpu-02")
    await _submit()
    claimed = (await _claim(client, token)).json()

    stale = {**claimed, "lease_token": str(uuid.uuid4())}
    assert (await _call(client, token, stale, "heartbeat")).status_code == 409
    assert (await _call(client, other, claimed, "heartbeat")).status_code == 409
    assert (await _call(client, token, claimed, "heartbeat")).status_code == 200


@pytest.mark.asyncio
async def test_a_revoked_worker_is_refused(client: httpx2.AsyncClient) -> None:
    token = await _worker_token(client)
    await _submit()
    claimed = (await _claim(client, token)).json()
    listed = await client.get("/api/v1/admin/remote-workers", headers=ADMIN)
    worker_id = listed.json()["workers"][0]["worker_id"]

    await client.post(f"/api/v1/admin/remote-workers/{worker_id}/revoke", headers=ADMIN)

    assert (await _call(client, token, claimed, "heartbeat")).status_code == 401


@pytest.mark.asyncio
async def test_completion_needs_every_required_output_in_the_bucket(
    client: httpx2.AsyncClient, bucket: Bucket
) -> None:
    token = await _worker_token(client)
    simulation_id = await _submit()
    claimed = (await _claim(client, token)).json()
    report = {"calculation": CALCULATION, "travel_times": TRAVEL_TIMES}

    unnamed = await _call(
        client, token, claimed, "complete", outputs=REQUIRED[1:], **report
    )
    assert unnamed.status_code == 422
    assert REQUIRED[0] in unnamed.json()["detail"]

    await _upload(client, token, claimed, bucket, REQUIRED[1:])
    absent = await _call(client, token, claimed, "complete", outputs=REQUIRED, **report)
    assert absent.status_code == 422
    assert REQUIRED[0] in absent.json()["detail"]

    unknown = await _call(client, token, claimed, "uploads", outputs=["secrets"])
    assert unknown.status_code == 422
    assert (await _job(simulation_id))["status"] == "running"


@pytest.mark.asyncio
async def test_the_routes_are_off_without_a_broker(
    client: httpx2.AsyncClient,
) -> None:
    token = await _worker_token(client)
    await broker.close_broker()

    assert (await _claim(client, token)).status_code == 503
