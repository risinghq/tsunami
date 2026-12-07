"""The admin overview read against PostgreSQL, with real queue rows."""

import uuid
from datetime import UTC, datetime
from typing import Any

import pytest
from rqueue import Queue

from api.core import db, repository
from api.core.settings import COMPUTE_QUEUE, COMPUTE_QUEUE_SCHEMA
from api.core.tasks import RUN_SIMULATION, enqueue_simulation
from tsdhn.domain import EarthquakeInput

pytestmark = pytest.mark.integration

SCHEMA = COMPUTE_QUEUE_SCHEMA
INPUT = EarthquakeInput(
    Mw=8.0, h=10.0, lat0=-20.5, lon0=-70.5, origin=datetime(2026, 1, 23, tzinfo=UTC)
)


async def _overview(queue: Queue) -> dict[str, Any]:
    return await repository.admin_overview(
        queue_schema=queue.schema, queue_name=queue.name
    )


async def _submit() -> str:
    simulation_id = str(uuid.uuid4())
    await repository.create_or_get_job(
        data=INPUT,
        simulation_id=simulation_id,
        defer=enqueue_simulation,
        model="legacy",
    )
    return simulation_id


async def _beat(worker_id: str, seconds_ago: float = 0.0) -> None:
    async with db.acquire() as conn:
        await conn.execute(
            f"INSERT INTO {SCHEMA}.runtime_heartbeats "  # noqa: S608
            "(kind, instance, queue, updated_at) "
            "VALUES ('worker', $1, $2, now() - make_interval(secs => $3))",
            worker_id,
            COMPUTE_QUEUE,
            seconds_ago,
        )


async def _lease_newest(worker_id: str) -> None:
    """Lease the newest queue job to `worker_id` and record its attempt."""
    async with db.acquire() as conn:
        job_id = await conn.fetchval(
            f"""
            UPDATE {SCHEMA}.jobs
            SET state = 'leased', attempt = 1, worker_id = $1,
                lease_token = gen_random_uuid(),
                leased_until = now() + interval '1 min'
            WHERE id = (SELECT id FROM {SCHEMA}.jobs ORDER BY seq DESC LIMIT 1)
            RETURNING id
            """,  # noqa: S608
            worker_id,
        )
        await conn.execute(
            f"INSERT INTO {SCHEMA}.job_attempts "  # noqa: S608
            "(job_id, queue, task, attempt, worker_id, lease_token) "
            "VALUES ($1, $2, $3, 1, $4, gen_random_uuid())",
            job_id,
            COMPUTE_QUEUE,
            RUN_SIMULATION,
            worker_id,
        )
        await conn.execute(
            f"""
            UPDATE compute.jobs SET status = 'running', step = 'tsunami',
                started_at = now()
            WHERE id = (SELECT (payload->>'compute_job_id')::uuid
                        FROM {SCHEMA}.jobs WHERE id = $1)
            """,  # noqa: S608
            job_id,
        )


@pytest.mark.asyncio
async def test_an_idle_deployment_has_no_workers_and_no_jobs(queue: Queue) -> None:
    assert await _overview(queue) == {
        "workers": [],
        "queue": {
            "queued": 0,
            "running": 0,
            "completed_last_day": 0,
            "failed_last_day": 0,
            "oldest_queued_age_seconds": 0.0,
        },
        "recent_jobs": [],
    }


@pytest.mark.asyncio
async def test_a_worker_shows_the_job_it_holds_and_the_job_names_it(
    queue: Queue,
) -> None:
    waiting = await _submit()
    running = await _submit()
    await _beat("tsdhn-worker-zeus-1")
    await _lease_newest("tsdhn-worker-zeus-1")

    overview = await _overview(queue)

    [worker] = overview["workers"]
    assert worker["worker_id"] == "tsdhn-worker-zeus-1"
    assert worker["online"] is True
    assert [job["simulation_id"] for job in worker["jobs"]] == [running]
    assert worker["jobs"][0]["step"] == "tsunami"
    assert overview["queue"]["queued"] == 1
    assert overview["queue"]["running"] == 1
    jobs = {job["simulation_id"]: job for job in overview["recent_jobs"]}
    assert jobs[running]["worker_id"] == "tsdhn-worker-zeus-1"
    assert jobs[waiting]["worker_id"] is None
    assert [job["simulation_id"] for job in overview["recent_jobs"]] == [
        running,
        waiting,
    ]


@pytest.mark.asyncio
async def test_a_silent_worker_is_offline_and_a_retired_one_is_gone(
    queue: Queue,
) -> None:
    await _beat("silent", seconds_ago=120)
    await _beat("retired", seconds_ago=2 * 86400)

    workers = (await _overview(queue))["workers"]

    assert [(worker["worker_id"], worker["online"]) for worker in workers] == [
        ("silent", False)
    ]


@pytest.mark.asyncio
async def test_a_foreign_queue_payload_does_not_break_the_overview(
    queue: Queue,
) -> None:
    await _beat("w1")
    async with db.acquire() as conn:
        await conn.execute(
            f"""
            INSERT INTO {SCHEMA}.jobs
                (id, queue, task, payload, state, attempt, max_attempts, worker_id,
                 lease_token, leased_until)
            VALUES ($1, $2, $3, '{{"compute_job_id": "not-a-uuid"}}'::jsonb,
                    'leased', 1, 3, 'w1', gen_random_uuid(),
                    now() + interval '1 min')
            """,  # noqa: S608
            uuid.uuid4(),
            COMPUTE_QUEUE,
            RUN_SIMULATION,
        )

    [worker] = (await _overview(queue))["workers"]

    assert worker["jobs"] == []
