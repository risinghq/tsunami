"""A remote worker runs simulations through the HTTP routes, against PostgreSQL.

Each test drives the worker routes the way a worker does, and reads outcomes
the way their readers do: clients through the job status routes, operators
through pgjob's `Admin`. The broker connects as a provisioned worker role, so
the tests also prove the role's grants cover every route.
"""

from __future__ import annotations

import asyncio
import uuid
from typing import Any

import httpx2
import pytest
from conftest import UseTiming
from pgjob import JobState, Queue
from pgjob.admin import Admin
from remote_api import (
    ADMIN,
    API,
    CALCULATION,
    INPUT,
    OPTIONAL,
    REQUIRED,
    RESULT,
    TRAVEL_TIMES,
    WAITING,
    completion,
    download,
    enroll,
    objects,
    queue_state,
    status,
    submit,
)

from api.core import broker, db
from api.core.tasks import RUN_SIMULATION
from tsdhn.domain import EarthquakeInput

pytestmark = pytest.mark.integration


async def _claim(client: httpx2.AsyncClient, token: str) -> httpx2.Response:
    return await client.post(
        f"{API}/worker/jobs/claim",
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
        f"{API}/worker/jobs/{claimed['job_id']}/{action}",
        json={"lease_token": claimed["lease_token"], **body},
        headers={"Authorization": f"Bearer {token}"},
    )


async def _upload(
    client: httpx2.AsyncClient, token: str, claimed: dict[str, Any], names: list[str]
) -> None:
    """PUT each output, named by its content, to the URL the API presigned for it."""
    response = await _call(client, token, claimed, "uploads", outputs=names)
    assert response.status_code == 200
    for target in response.json()["uploads"]:
        put = await client.put(target["url"], content=target["name"].encode())
        assert put.status_code == 200


async def _finish(
    client: httpx2.AsyncClient, token: str, claimed: dict[str, Any]
) -> httpx2.Response:
    """Upload the required outputs and report the run complete."""
    await _upload(client, token, claimed, objects(REQUIRED))
    return await _call(client, token, claimed, "complete", **completion(REQUIRED))


@pytest.mark.asyncio
async def test_a_worker_runs_a_simulation_that_clients_then_see_completed(
    client: httpx2.AsyncClient, admin: Admin
) -> None:
    token = await enroll(client)
    simulation_id = await submit(client)

    claimed = await _claimed(client, token)
    assert claimed["simulation_id"] == simulation_id
    assert claimed["attempt"] == 1
    assert EarthquakeInput(**claimed["input"]) == INPUT
    assert (await status(client, simulation_id))["status"] == "running"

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
    running = await status(client, simulation_id)
    assert running["step"] == "travel_times"
    assert running["calculation"]["dip"] == CALCULATION["dip"]
    assert running["travel_times"]["distances"] == TRAVEL_TIMES["distances"]

    outputs = [*REQUIRED, OPTIONAL]
    await _upload(client, token, claimed, objects(outputs))
    completed = await _call(client, token, claimed, "complete", **completion(outputs))

    assert completed.status_code == 204
    assert (await status(client, simulation_id))["status"] == "completed"
    listed = await client.get(f"{API}/jobs/{simulation_id}/outputs", headers=ADMIN)
    assert {output["name"] for output in listed.json()["outputs"]} == set(outputs)
    for name in objects(outputs):
        assert (await download(client, simulation_id, name)).content == name.encode()
    for name, document in completion(outputs)["documents"].items():
        assert (await download(client, simulation_id, name)).json() == document
    assert await queue_state(admin, claimed["job_id"]) == JobState.SUCCEEDED


@pytest.mark.asyncio
async def test_a_claim_on_an_empty_queue_answers_no_content(
    client: httpx2.AsyncClient,
) -> None:
    token = await enroll(client)

    assert (await _claim(client, token)).status_code == 204


@pytest.mark.asyncio
async def test_a_waiting_claim_gets_a_simulation_submitted_during_the_wait(
    client: httpx2.AsyncClient, use_timing: UseTiming
) -> None:
    token = await enroll(client)
    use_timing(**WAITING)

    waiting = asyncio.create_task(_claim(client, token))
    simulation_id = await submit(client)
    claimed = await waiting

    assert claimed.status_code == 200
    assert claimed.json()["simulation_id"] == simulation_id


@pytest.mark.asyncio
async def test_a_worker_takes_over_a_job_whose_lease_lapsed(
    client: httpx2.AsyncClient, admin: Admin, use_timing: UseTiming
) -> None:
    """The first worker can no longer touch the job; the second one's result stands."""
    first = await enroll(client, "gpu-01")
    second = await enroll(client, "gpu-02")
    simulation_id = await submit(client)
    use_timing(lease_seconds=0.1)
    lapsed = await _claimed(client, first)

    use_timing(**WAITING)
    taken = await _claimed(client, second)
    assert taken["simulation_id"] == simulation_id
    assert taken["attempt"] == 2

    refused: dict[str, dict[str, Any]] = {
        "heartbeat": {},
        "progress": {"message": "Computing"},
        "uploads": {"outputs": objects(REQUIRED)},
        "complete": completion(REQUIRED),
        "fail": {"error_type": "ValueError"},
    }
    for action, body in refused.items():
        response = await _call(client, first, lapsed, action, **body)
        assert response.status_code == 409, action

    assert (await _finish(client, second, taken)).status_code == 204
    assert (await status(client, simulation_id))["status"] == "completed"
    assert await queue_state(admin, taken["job_id"]) == JobState.SUCCEEDED


@pytest.mark.asyncio
async def test_a_transient_failure_runs_again_and_a_permanent_one_ends_the_job(
    client: httpx2.AsyncClient, admin: Admin, use_timing: UseTiming
) -> None:
    token = await enroll(client)
    simulation_id = await submit(client)
    first = await _claimed(client, token)

    retried = await _call(
        client, token, first, "fail", error_type="TimeoutError", transient=True
    )
    assert retried.status_code == 200
    assert retried.json() == {"will_retry": True}
    assert (await status(client, simulation_id))["status"] != "failed"

    use_timing(**WAITING)
    second = await _claimed(client, token)
    assert second["simulation_id"] == simulation_id
    assert second["attempt"] == 2

    failed = await _call(client, token, second, "fail", error_type="ValueError")
    assert failed.status_code == 200
    assert failed.json() == {"will_retry": False}
    assert (await status(client, simulation_id))["status"] == "failed"
    assert await queue_state(admin, second["job_id"]) == JobState.FAILED


@pytest.mark.asyncio
async def test_a_claim_does_not_rerun_a_completed_simulation(
    client: httpx2.AsyncClient, admin: Admin
) -> None:
    """An operator retry of a finished queue job settles it without a new run."""
    token = await enroll(client)
    simulation_id = await submit(client)
    claimed = await _claimed(client, token)
    assert (await _finish(client, token, claimed)).status_code == 204

    await admin.retry_job(uuid.UUID(claimed["job_id"]))

    assert (await _claim(client, token)).status_code == 204
    assert await queue_state(admin, claimed["job_id"]) == JobState.SUCCEEDED
    assert (await status(client, simulation_id))["status"] == "completed"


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
    token = await enroll(client)
    async with db.acquire() as conn:
        job = await queue.enqueue(conn, task=RUN_SIMULATION, payload=payload)

    assert (await _claim(client, token)).status_code == 204
    assert await queue_state(admin, job.id) == JobState.FAILED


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
    token = await enroll(client, "gpu-01")
    other = await enroll(client, "gpu-02")
    await submit(client)
    claimed = await _claimed(client, token)

    if caller == "stale-token":
        response = await _call(
            client, token, {**claimed, "lease_token": str(uuid.uuid4())}, "heartbeat"
        )
    elif caller == "other-worker":
        response = await _call(client, other, claimed, "heartbeat")
    else:
        listed = await client.get(f"{API}/admin/remote-workers", headers=ADMIN)
        worker_id = next(
            worker["worker_id"]
            for worker in listed.json()["workers"]
            if worker["name"] == "gpu-01"
        )
        await client.post(
            f"{API}/admin/remote-workers/{worker_id}/revoke", headers=ADMIN
        )
        response = await _call(client, token, claimed, "heartbeat")

    assert response.status_code == expected


@pytest.mark.asyncio
async def test_completion_needs_every_required_output_uploaded(
    client: httpx2.AsyncClient,
) -> None:
    token = await enroll(client)
    simulation_id = await submit(client)
    claimed = await _claimed(client, token)
    unnamed = await _call(
        client, token, claimed, "complete", **completion(REQUIRED[1:])
    )
    assert unnamed.status_code == 422
    not_uploaded = await _call(
        client, token, claimed, "complete", **completion(REQUIRED)
    )
    assert not_uploaded.status_code == 422
    without_documents = {**completion(REQUIRED), "documents": {}}
    await _upload(client, token, claimed, objects(REQUIRED))
    undocumented = await _call(client, token, claimed, "complete", **without_documents)
    assert undocumented.status_code == 422
    for refused in (["secrets"], [REQUIRED[0]]):
        unknown = await _call(client, token, claimed, "uploads", outputs=refused)
        assert unknown.status_code == 422, refused
    assert (await status(client, simulation_id))["status"] == "running"

    completed = await _call(client, token, claimed, "complete", **completion(REQUIRED))
    assert completed.status_code == 204


@pytest.mark.asyncio
async def test_the_routes_are_unavailable_without_a_broker(
    client: httpx2.AsyncClient,
) -> None:
    token = await enroll(client)
    await broker.close_broker()

    assert (await _claim(client, token)).status_code == 503
