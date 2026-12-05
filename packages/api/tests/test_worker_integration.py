"""A real rqueue.Worker running the simulation task against PostgreSQL."""

import asyncio
import threading
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import asyncpg
import pytest
from rqueue import Admin, Queue, Worker

from api.core import db, repository, tasks
from api.core.errors import TransientInfraError
from api.core.settings import COMPUTE_QUEUE_SCHEMA
from api.core.storage import output_store
from api.core.tasks import RUN_SIMULATION, enqueue_simulation
from tsdhn.domain import CalculationResponse, EarthquakeInput, TsunamiTravelResponse
from tsdhn.engine import OutputFile, SimulationOutputs, SimulationResult
from tsdhn.runtime import RuntimeContext

pytestmark = pytest.mark.integration

db_module: Any = db

ORIGIN = datetime(2026, 1, 23, tzinfo=UTC)
INPUT = EarthquakeInput(Mw=8.0, h=10.0, lat0=-20.5, lon0=-70.5, origin=ORIGIN)

# An attempt number far beyond any this suite reaches, so a takeover is
# unmistakable in both the queue row and the compute row.
_TAKEOVER_ATTEMPT = 99


def _result(root: Path) -> SimulationResult:
    output_path = root / "calculation.json"
    output_path.write_text("{}", encoding="utf-8")
    return SimulationResult(
        calculation=CalculationResponse(
            length=1.0,
            width=2.0,
            dislocation=3.0,
            seismic_moment=4.0,
            tsunami_warning="none",
            distance_to_coast=5.0,
            azimuth=6.0,
            dip=7.0,
            epicenter_location="0.00/0.00",
            rectangle_parameters={},
            rectangle_corners=[],
        ),
        travel_times=TsunamiTravelResponse(
            arrival_times={"PORT": ORIGIN + timedelta(hours=1)},
            distances={"PORT": 100.0},
        ),
        runtime=RuntimeContext(model_dir=root, model_version="test"),
        outputs=SimulationOutputs(
            root=root,
            files=(OutputFile("calculation", output_path, "application/json"),),
        ),
    )


async def _submit(simulation_id: str) -> uuid.UUID:
    await repository.create_or_get_job(
        data=INPUT,
        simulation_id=simulation_id,
        defer=enqueue_simulation,
        model="legacy",
    )
    async with db.acquire() as conn:
        compute_job_id: uuid.UUID = await conn.fetchval(
            "SELECT id FROM compute.jobs WHERE simulation_id = $1",
            uuid.UUID(simulation_id),
        )
    return compute_job_id


async def _queue_row(compute_job_id: uuid.UUID) -> Any:
    async with db.acquire() as conn:
        return await conn.fetchrow(
            f"SELECT * FROM {COMPUTE_QUEUE_SCHEMA}.jobs "  # noqa: S608
            "WHERE payload->>'compute_job_id' = $1",
            str(compute_job_id),
        )


def _worker(queue: Queue) -> Worker:
    return Worker(queue, worker_id="test-worker", concurrency=2, lease_duration=30.0)


@pytest.mark.asyncio
async def test_a_queued_simulation_runs_to_completion_on_a_bounded_thread(
    queue: Queue, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    simulation_id = str(uuid.uuid4())
    monkeypatch.setattr(tasks, "JOBS_DIR", tmp_path / "jobs")
    (tmp_path / "jobs" / simulation_id).mkdir(parents=True)
    kernel_threads: list[str] = []

    def run_simulation(
        _data: EarthquakeInput,
        work_dir: Path,
        *,
        resume: bool,
        model: str,
        on_progress: Any,
    ) -> SimulationResult:
        kernel_threads.append(threading.current_thread().name)
        on_progress(
            "Processing tsunami",
            {"step": "tsunami", "step_index": 3, "total_steps": 8},
        )
        return _result(work_dir)

    monkeypatch.setattr(tasks, "run_simulation", run_simulation)
    monkeypatch.setattr(
        output_store,
        "upload_simulation_result",
        lambda **_kwargs: ("results", "simulations/x/metadata.json"),
    )

    compute_job_id = await _submit(simulation_id)
    await _worker(queue).drain(timeout=60)

    status = await repository.get_job_status(simulation_id)
    assert status["status"] == "completed"
    assert status["outputs"] == ["calculation"]

    row = await _queue_row(compute_job_id)
    assert row["state"] == "succeeded"
    assert row["attempt"] == 1
    assert row["error_type"] is None

    # rqueue installs its own bounded default executor, so a bare
    # asyncio.to_thread lands there rather than on the interpreter's default.
    assert kernel_threads
    assert kernel_threads[0].startswith("rqueue-test-worker")
    assert kernel_threads[0] != threading.current_thread().name

    assert not (tmp_path / "jobs" / simulation_id).exists()


@pytest.mark.asyncio
async def test_a_pipeline_error_fails_the_job_after_one_attempt(
    queue: Queue, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    simulation_id = str(uuid.uuid4())
    monkeypatch.setattr(tasks, "JOBS_DIR", tmp_path / "jobs")

    def fail(*_args: Any, **_kwargs: Any) -> SimulationResult:
        raise RuntimeError("bad epicenter")

    monkeypatch.setattr(tasks, "run_simulation", fail)

    compute_job_id = await _submit(simulation_id)
    await _worker(queue).drain(timeout=60)

    row = await _queue_row(compute_job_id)
    assert row["state"] == "failed"
    assert row["attempt"] == 1
    assert row["error_type"] == "RuntimeError"

    status = await repository.get_job_status(simulation_id)
    assert status["status"] == "failed"
    assert status["error"] == "Simulation failed (RuntimeError)"


@pytest.mark.asyncio
async def test_a_transient_error_is_retried_within_its_budget(
    queue: Queue, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from api.core.errors import TransientInfraError

    simulation_id = str(uuid.uuid4())
    monkeypatch.setattr(tasks, "JOBS_DIR", tmp_path / "jobs")

    def fail(*_args: Any, **_kwargs: Any) -> SimulationResult:
        raise TransientInfraError("storage unavailable")

    monkeypatch.setattr(tasks, "run_simulation", fail)

    compute_job_id = await _submit(simulation_id)
    await _worker(queue).drain(timeout=60)

    row = await _queue_row(compute_job_id)
    # The backoff schedules the next attempt in the future, so drain() returns
    # with the job pending.
    assert row["state"] == "pending"
    assert row["attempt"] == 1
    assert row["error_type"] == "TransientInfraError"

    status = await repository.get_job_status(simulation_id)
    assert status["status"] == "running"
    assert status["details"] == "Retrying after transient error (TransientInfraError)"


@pytest.mark.asyncio
async def test_a_job_whose_compute_row_vanished_fails_permanently(
    queue: Queue, tmp_path: Path
) -> None:
    compute_job_id = uuid.uuid4()
    async with db.acquire() as conn:
        await tasks.enqueue_simulation(conn, compute_job_id)

    await _worker(queue).drain(timeout=60)

    row = await _queue_row(compute_job_id)
    assert row["state"] == "failed"
    assert row["attempt"] == 1
    assert row["error_type"] == "PermanentFailure"


@pytest.mark.asyncio
async def test_an_undecodable_payload_fails_before_the_handler_runs(
    queue: Queue, monkeypatch: pytest.MonkeyPatch
) -> None:
    def unreached(*_args: Any, **_kwargs: Any) -> SimulationResult:
        pytest.fail("the handler must not run for a payload that cannot decode")

    monkeypatch.setattr(tasks, "run_simulation", unreached)

    async with db.acquire() as conn:
        await queue.enqueue(
            conn, task=RUN_SIMULATION, payload={"compute_job_id": "not-a-uuid"}
        )

    await _worker(queue).drain(timeout=60)

    async with db.acquire() as conn:
        row = await conn.fetchrow(
            f"SELECT state, attempt, error_type FROM {COMPUTE_QUEUE_SCHEMA}.jobs"  # noqa: S608
        )
    assert row is not None
    assert row["state"] == "failed"
    assert row["error_type"] == "PayloadDecodeError"


async def _heartbeat_for(pool: asyncpg.Pool, path: Path, seconds: float) -> None:
    stop = asyncio.Event()
    beating = asyncio.create_task(tasks.run_heartbeat(path, pool, stop, interval=0.01))
    await asyncio.sleep(seconds)
    stop.set()
    await beating


@pytest.mark.asyncio
async def test_the_heartbeat_file_is_touched_while_the_database_answers(
    queue: Queue, tmp_path: Path
) -> None:
    path = tmp_path / "heartbeat"

    await _heartbeat_for(db.get_pool(), path, 0.3)
    first = path.stat().st_mtime_ns
    await _heartbeat_for(db.get_pool(), path, 0.3)

    assert path.stat().st_mtime_ns > first


@pytest.mark.asyncio
async def test_the_heartbeat_file_stays_absent_when_the_database_is_unreachable(
    tmp_path: Path,
) -> None:
    path = tmp_path / "heartbeat"
    pool = await asyncpg.create_pool(
        "postgresql://nobody:nothing@127.0.0.1:1/none", min_size=0, timeout=1
    )
    try:
        await _heartbeat_for(pool, path, 0.3)
    finally:
        await pool.close()

    assert not path.exists()


async def _put_on_its_last_attempt(compute_job_id: uuid.UUID) -> None:
    """Shrink the job's budget so one lease expiry exhausts it.

    Three real expiries would cost three lease durations of wall clock and
    prove nothing the first one does not: what is under test is what happens
    when recovery has no attempt left to give, not how it counts to three.
    """
    async with db.acquire() as conn:
        await conn.execute(
            f"UPDATE {COMPUTE_QUEUE_SCHEMA}.jobs SET max_attempts = 1 "  # noqa: S608
            "WHERE payload->>'compute_job_id' = $1",
            str(compute_job_id),
        )


@pytest.mark.asyncio
async def test_a_crash_that_exhausts_the_lease_budget_is_reconciled(
    queue: Queue, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    simulation_id = str(uuid.uuid4())
    monkeypatch.setattr(tasks, "JOBS_DIR", tmp_path / "jobs")

    def unreached(*_args: Any, **_kwargs: Any) -> SimulationResult:
        pytest.fail("recovery must not re-invoke the simulation handler")

    monkeypatch.setattr(tasks, "run_simulation", unreached)

    compute_job_id = await _submit(simulation_id)
    await _put_on_its_last_attempt(compute_job_id)

    # A worker claims the job, marks it started, and dies. No heartbeat renews
    # the sub-second lease.
    async with db.acquire() as conn:
        claimed = await queue.storage.claim(
            conn,
            queue=queue.name,
            worker_id="crashed-worker",
            tasks=[RUN_SIMULATION],
            limit=1,
            lease_seconds=0.2,
        )
        assert len(claimed) == 1
        await repository.mark_started(conn, compute_job_id, uuid.UUID(simulation_id), 1)

    await asyncio.sleep(0.4)
    await _worker(queue).drain(timeout=60)

    row = await _queue_row(compute_job_id)
    assert row["state"] == "failed"
    assert row["error_type"] == "LeaseExpired"

    assert (await repository.get_job_status(simulation_id))["status"] == "running"

    await tasks.reconcile_terminal_jobs(grace=timedelta(0))

    status = await repository.get_job_status(simulation_id)
    assert status["status"] == "failed"
    assert status["error"] == (
        "Simulation stopped without reporting a result; "
        "status reconciled from the task queue (LeaseExpired)"
    )
    assert status["finished_at"] is not None

    assert (
        await repository.reconcile_terminal_jobs(
            queue_schema=queue.schema,
            queue_name=queue.name,
            task=RUN_SIMULATION,
            cutoff=datetime.now().astimezone(),
        )
        == []
    )


@pytest.mark.asyncio
async def test_reconciliation_leaves_a_finished_job_alone(
    queue: Queue, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    simulation_id = str(uuid.uuid4())
    monkeypatch.setattr(tasks, "JOBS_DIR", tmp_path / "jobs")
    (tmp_path / "jobs" / simulation_id).mkdir(parents=True)
    monkeypatch.setattr(
        tasks,
        "run_simulation",
        lambda _data, work_dir, **_kwargs: _result(work_dir),
    )
    monkeypatch.setattr(
        output_store,
        "upload_simulation_result",
        lambda **_kwargs: ("results", "simulations/x/metadata.json"),
    )

    compute_job_id = await _submit(simulation_id)
    await _worker(queue).drain(timeout=60)
    assert (await repository.get_job_status(simulation_id))["status"] == "completed"

    async with db.acquire() as conn:
        await conn.execute(
            f"UPDATE {COMPUTE_QUEUE_SCHEMA}.jobs "  # noqa: S608
            "SET state = 'failed', error_type = 'LeaseExpired' "
            "WHERE payload->>'compute_job_id' = $1",
            str(compute_job_id),
        )
    await tasks.reconcile_terminal_jobs(grace=timedelta(0))

    assert (await repository.get_job_status(simulation_id))["status"] == "completed"


@pytest.mark.asyncio
async def test_a_transient_finalization_failure_is_reported_as_retrying(
    queue: Queue, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    simulation_id = str(uuid.uuid4())
    monkeypatch.setattr(tasks, "JOBS_DIR", tmp_path / "jobs")
    (tmp_path / "jobs" / simulation_id).mkdir(parents=True)
    monkeypatch.setattr(
        tasks, "run_simulation", lambda _data, work_dir, **_kwargs: _result(work_dir)
    )

    def storage_is_down(**_kwargs: Any) -> tuple[str, str]:
        raise TransientInfraError("output upload failed")

    monkeypatch.setattr(output_store, "upload_simulation_result", storage_is_down)

    compute_job_id = await _submit(simulation_id)
    await _worker(queue).drain(timeout=60)

    row = await _queue_row(compute_job_id)
    assert row["state"] == "pending"
    assert row["error_type"] == "TransientInfraError"

    # crash_recovery_e2e.sh scenario 3 waits for this text.
    status = await repository.get_job_status(simulation_id)
    assert status["status"] == "running"
    assert status["details"] == "Retrying after transient error (TransientInfraError)"
    assert (tmp_path / "jobs" / simulation_id).exists()


@pytest.mark.asyncio
async def test_a_redelivered_completed_job_is_not_run_again(
    queue: Queue, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    simulation_id = str(uuid.uuid4())
    monkeypatch.setattr(tasks, "JOBS_DIR", tmp_path / "jobs")
    work_dir = tmp_path / "jobs" / simulation_id
    work_dir.mkdir(parents=True)
    monkeypatch.setattr(
        tasks, "run_simulation", lambda _data, wd, **_kwargs: _result(wd)
    )
    monkeypatch.setattr(
        output_store,
        "upload_simulation_result",
        lambda **_kwargs: ("results", "simulations/x/metadata.json"),
    )

    compute_job_id = await _submit(simulation_id)
    await _worker(queue).drain(timeout=60)
    finished = await repository.get_job_status(simulation_id)
    assert finished["status"] == "completed"

    # rqueue delivers at least once. Put the queue row back the way a worker
    # that died between complete_job and finalization leaves it.
    work_dir.mkdir(parents=True, exist_ok=True)
    async with db.acquire() as conn, conn.transaction():
        queue_job_id = await conn.fetchval(
            f"UPDATE {COMPUTE_QUEUE_SCHEMA}.jobs "  # noqa: S608
            "SET state = 'pending', finished_at = NULL, attempt = 0 "
            "WHERE payload->>'compute_job_id' = $1 RETURNING id",
            str(compute_job_id),
        )
        await conn.execute(
            f"DELETE FROM {COMPUTE_QUEUE_SCHEMA}.job_attempts "  # noqa: S608
            "WHERE job_id = $1",
            queue_job_id,
        )

    def unreached(*_args: Any, **_kwargs: Any) -> SimulationResult:
        pytest.fail("a completed job must not be simulated again")

    monkeypatch.setattr(tasks, "run_simulation", unreached)
    await _worker(queue).drain(timeout=60)

    redelivered = await repository.get_job_status(simulation_id)
    assert redelivered["status"] == "completed"
    assert redelivered["finished_at"] == finished["finished_at"]
    assert (await _queue_row(compute_job_id))["state"] == "succeeded"
    assert not work_dir.exists()


@pytest.mark.asyncio
async def test_one_unreadable_payload_does_not_abort_the_reconciliation_pass(
    queue: Queue, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    simulation_id = str(uuid.uuid4())
    monkeypatch.setattr(tasks, "JOBS_DIR", tmp_path / "jobs")

    compute_job_id = await _submit(simulation_id)
    await _put_on_its_last_attempt(compute_job_id)
    async with db.acquire() as conn:
        claimed = await queue.storage.claim(
            conn,
            queue=queue.name,
            worker_id="crashed-worker",
            tasks=[RUN_SIMULATION],
            limit=1,
            lease_seconds=0.2,
        )
        assert len(claimed) == 1
        await repository.mark_started(conn, compute_job_id, uuid.UUID(simulation_id), 1)

        # A uuid cast of this payload would abort the whole reconciliation
        # statement.
        await conn.execute(
            f"""
            INSERT INTO {COMPUTE_QUEUE_SCHEMA}.jobs
                (queue, task, payload, state, attempt, max_attempts, finished_at)
            VALUES ($1, $2, '{{"compute_job_id": "not-a-uuid"}}'::jsonb,
                    'failed', 1, 1, now())
            """,  # noqa: S608
            queue.name,
            RUN_SIMULATION,
        )

    await asyncio.sleep(0.4)
    await _worker(queue).drain(timeout=60)

    await tasks.reconcile_terminal_jobs(grace=timedelta(0))

    assert (await repository.get_job_status(simulation_id))["status"] == "failed"


@pytest.mark.asyncio
async def test_a_stale_attempt_cannot_undo_a_reconciled_failure(
    queue: Queue, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The abandoned kernel thread still owns the row, so only the status
    predicate on the progress UPDATE refuses its write."""
    simulation_id = str(uuid.uuid4())
    monkeypatch.setattr(tasks, "JOBS_DIR", tmp_path / "jobs")

    compute_job_id = await _submit(simulation_id)
    await _put_on_its_last_attempt(compute_job_id)

    async with db.acquire() as conn:
        claimed = await queue.storage.claim(
            conn,
            queue=queue.name,
            worker_id="crashed-worker",
            tasks=[RUN_SIMULATION],
            limit=1,
            lease_seconds=0.2,
        )
        assert len(claimed) == 1
        attempt = claimed[0].job.attempt
        assert await repository.mark_started(
            conn, compute_job_id, uuid.UUID(simulation_id), attempt
        )

    await asyncio.sleep(0.4)
    await _worker(queue).drain(timeout=60)
    await tasks.reconcile_terminal_jobs(grace=timedelta(0))
    assert (await repository.get_job_status(simulation_id))["status"] == "failed"

    async with db.acquire() as conn:
        written = await repository.record_progress(
            conn,
            compute_job_id,
            uuid.UUID(simulation_id),
            "Processing tsunami",
            {"step": "tsunami", "step_index": 3, "total_steps": 8},
            attempt,
        )

    assert written is False
    status = await repository.get_job_status(simulation_id)
    assert status["status"] == "failed"
    assert status["step"] != "tsunami"
    assert status["error"] == (
        "Simulation stopped without reporting a result; "
        "status reconciled from the task queue (LeaseExpired)"
    )


async def _reconcile_a_wedged_attempt(
    simulation_id: str, compute_job_id: uuid.UUID, queue: Queue
) -> int:
    """Spend a job's last lease without finalizing it, then reconcile it.

    Returns the attempt number the wedged worker still holds.
    """
    await _put_on_its_last_attempt(compute_job_id)
    async with db.acquire() as conn:
        claimed = await queue.storage.claim(
            conn,
            queue=queue.name,
            worker_id="wedged-worker",
            tasks=[RUN_SIMULATION],
            limit=1,
            lease_seconds=0.2,
        )
        assert len(claimed) == 1
        attempt = int(claimed[0].job.attempt)
        assert await repository.mark_started(
            conn, compute_job_id, uuid.UUID(simulation_id), attempt
        )

    await asyncio.sleep(0.4)
    await _worker(queue).drain(timeout=60)
    assert (await _queue_row(compute_job_id))["state"] == "failed"

    await tasks.reconcile_terminal_jobs(grace=timedelta(0))
    assert (await repository.get_job_status(simulation_id))["status"] == "failed"
    return attempt


@pytest.mark.asyncio
async def test_reconciliation_does_not_fail_a_newer_live_attempt(
    queue: Queue, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The pass reads the queue once, in a MATERIALIZED CTE, then blocks on the
    compute row's lock. An operator retry that starts inside that wait owns
    the row by the time the pass writes, so the pass must leave it running."""
    simulation_id = str(uuid.uuid4())
    monkeypatch.setattr(tasks, "JOBS_DIR", tmp_path / "jobs")
    compute_job_id = await _submit(simulation_id)

    await _put_on_its_last_attempt(compute_job_id)
    async with db.acquire() as conn:
        claimed = await queue.storage.claim(
            conn,
            queue=queue.name,
            worker_id="wedged-worker",
            tasks=[RUN_SIMULATION],
            limit=1,
            lease_seconds=0.2,
        )
        assert len(claimed) == 1
        stale_attempt = int(claimed[0].job.attempt)
        assert await repository.mark_started(
            conn, compute_job_id, uuid.UUID(simulation_id), stale_attempt
        )

    await asyncio.sleep(0.4)
    await _worker(queue).drain(timeout=60)
    queue_row = await _queue_row(compute_job_id)
    assert queue_row["state"] == "failed"
    assert (await repository.get_job_status(simulation_id))["status"] == "running"

    blocker = await db_module.get_pool().acquire()
    try:
        transaction = blocker.transaction()
        await transaction.start()
        await blocker.fetchval(
            "SELECT id FROM compute.jobs WHERE id = $1 FOR UPDATE", compute_job_id
        )

        pass_task = asyncio.create_task(
            tasks.reconcile_terminal_jobs(grace=timedelta(0))
        )
        await asyncio.sleep(0.3)
        assert not pass_task.done(), "the pass should be blocked on the row lock"

        # `now()` is fixed at this transaction's start, so a retry scheduled
        # at the current time would still look future to the claim below.
        await Admin(queue.pool, schema=queue.schema).retry_job(
            queue_row["id"],
            scheduled_at=datetime.now().astimezone() - timedelta(minutes=1),
        )
        reclaimed = await queue.storage.claim(
            blocker,
            queue=queue.name,
            worker_id="retry-worker",
            tasks=[RUN_SIMULATION],
            limit=1,
            lease_seconds=30.0,
        )
        assert len(reclaimed) == 1
        newer_attempt = int(reclaimed[0].job.attempt)
        assert newer_attempt > stale_attempt
        assert await repository.mark_started(
            blocker, compute_job_id, uuid.UUID(simulation_id), newer_attempt
        )
        await transaction.commit()
        await pass_task
    finally:
        await db_module.get_pool().release(blocker)

    status = await repository.get_job_status(simulation_id)
    assert status["status"] == "running"
    assert status["error"] is None
    assert status["finished_at"] is None

    async with db.acquire() as conn:
        owner = await conn.fetchval(
            "SELECT owner_attempt FROM compute.jobs WHERE id = $1", compute_job_id
        )
    assert owner == newer_attempt

    async with db.acquire() as conn:
        assert await repository.record_progress(
            conn,
            compute_job_id,
            uuid.UUID(simulation_id),
            "Processing tsunami",
            {"step": "tsunami"},
            newer_attempt,
        )


@pytest.mark.asyncio
async def test_a_wedged_attempt_cannot_reclaim_a_reconciled_job(
    queue: Queue, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A reconciled row is never reconciled again, so a stale `mark_started`
    that reopened it would leave it `running` under a failed queue row. The
    fence compares attempt numbers, so an operator retry still starts."""
    simulation_id = str(uuid.uuid4())
    monkeypatch.setattr(tasks, "JOBS_DIR", tmp_path / "jobs")
    compute_job_id = await _submit(simulation_id)
    attempt = await _reconcile_a_wedged_attempt(simulation_id, compute_job_id, queue)

    async with db.acquire() as conn:
        owner = await conn.fetchval(
            "SELECT owner_attempt FROM compute.jobs WHERE id = $1", compute_job_id
        )
        assert owner == attempt

        reclaimed = await repository.mark_started(
            conn, compute_job_id, uuid.UUID(simulation_id), attempt
        )

    assert reclaimed is False
    status = await repository.get_job_status(simulation_id)
    assert status["status"] == "failed"
    assert status["finished_at"] is not None
    assert status["error"] == (
        "Simulation stopped without reporting a result; "
        "status reconciled from the task queue (LeaseExpired)"
    )

    # `Admin.retry_job` raises the attempt ceiling and never resets the counter.
    await Admin(queue.pool, schema=queue.schema).retry_job(
        (await _queue_row(compute_job_id))["id"]
    )
    async with db.acquire() as conn:
        claimed = await queue.storage.claim(
            conn,
            queue=queue.name,
            worker_id="retry-worker",
            tasks=[RUN_SIMULATION],
            limit=1,
            lease_seconds=30.0,
        )
        assert len(claimed) == 1
        retry_attempt = int(claimed[0].job.attempt)
        assert retry_attempt > attempt
        assert await repository.mark_started(
            conn, compute_job_id, uuid.UUID(simulation_id), retry_attempt
        )

    retried = await repository.get_job_status(simulation_id)
    assert retried["status"] == "running"
    assert retried["error"] is None
    assert retried["finished_at"] is None


@pytest.mark.asyncio
async def test_a_job_reconciled_before_it_ever_started_stays_failed(
    queue: Queue, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A NULL `owner_attempt` matches any claim, so reconciliation stamps the
    queue's attempt on a row no attempt started."""
    simulation_id = str(uuid.uuid4())
    monkeypatch.setattr(tasks, "JOBS_DIR", tmp_path / "jobs")
    compute_job_id = await _submit(simulation_id)
    await _put_on_its_last_attempt(compute_job_id)

    async with db.acquire() as conn:
        claimed = await queue.storage.claim(
            conn,
            queue=queue.name,
            worker_id="wedged-before-start",
            tasks=[RUN_SIMULATION],
            limit=1,
            lease_seconds=0.2,
        )
        assert len(claimed) == 1
        attempt = int(claimed[0].job.attempt)
        owner = await conn.fetchval(
            "SELECT owner_attempt FROM compute.jobs WHERE id = $1", compute_job_id
        )
        assert owner is None

    await asyncio.sleep(0.4)
    await _worker(queue).drain(timeout=60)
    await tasks.reconcile_terminal_jobs(grace=timedelta(0))
    assert (await repository.get_job_status(simulation_id))["status"] == "failed"

    async with db.acquire() as conn:
        stamped = await conn.fetchval(
            "SELECT owner_attempt FROM compute.jobs WHERE id = $1", compute_job_id
        )
        assert stamped == attempt

        reclaimed = await repository.mark_started(
            conn, compute_job_id, uuid.UUID(simulation_id), attempt
        )

    assert reclaimed is False
    assert (await repository.get_job_status(simulation_id))["status"] == "failed"


@pytest.mark.asyncio
async def test_a_wedged_attempt_cannot_complete_a_reconciled_job(
    queue: Queue,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The wedged worker still owns the row, so the status predicate refuses its
    result. The refusal logs where the uploaded objects are."""
    simulation_id = str(uuid.uuid4())
    monkeypatch.setattr(tasks, "JOBS_DIR", tmp_path / "jobs")
    monkeypatch.setattr(
        output_store,
        "upload_simulation_result",
        lambda **_kwargs: ("results", "simulations/wedged/metadata.json"),
    )
    compute_job_id = await _submit(simulation_id)
    attempt = await _reconcile_a_wedged_attempt(simulation_id, compute_job_id, queue)

    async with db.acquire() as conn:
        row = await repository.fetch_by_id(conn, compute_job_id)
        assert row is not None
        with caplog.at_level("ERROR"):
            recorded = await repository.complete_job(
                conn, row, _result(tmp_path), attempt
            )

    assert recorded is False
    assert "simulations/wedged/metadata.json" in caplog.text

    status = await repository.get_job_status(simulation_id)
    assert status["status"] == "failed"
    assert status["outputs"] == []
    assert status["error"] == (
        "Simulation stopped without reporting a result; "
        "status reconciled from the task queue (LeaseExpired)"
    )


@pytest.mark.asyncio
async def test_a_superseded_attempt_cannot_write_over_the_newer_one(
    queue: Queue, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    simulation_id = str(uuid.uuid4())
    monkeypatch.setattr(tasks, "JOBS_DIR", tmp_path / "jobs")
    compute_job_id = await _submit(simulation_id)
    job_uuid = uuid.UUID(simulation_id)

    async with db.acquire() as conn:
        assert await repository.mark_started(conn, compute_job_id, job_uuid, 1)
        assert await repository.mark_started(conn, compute_job_id, job_uuid, 2)
        assert await repository.record_progress(
            conn, compute_job_id, job_uuid, "Processing maxola", {"step": "maxola"}, 2
        )

        assert not await repository.record_progress(
            conn, compute_job_id, job_uuid, "Processing tsunami", {"step": "tsunami"}, 1
        )
        assert not await repository.mark_started(conn, compute_job_id, job_uuid, 1)

    status = await repository.get_job_status(simulation_id)
    assert status["step"] == "maxola"
    assert status["details"] == "Processing maxola"


@pytest.mark.asyncio
async def test_an_operator_retry_of_a_failed_job_can_still_start(
    queue: Queue, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """`Admin.retry_job` puts the same queue row back to pending, so
    `mark_started` accepts a failed compute row and refuses only a completed
    one."""
    simulation_id = str(uuid.uuid4())
    monkeypatch.setattr(tasks, "JOBS_DIR", tmp_path / "jobs")

    def fail(*_args: Any, **_kwargs: Any) -> SimulationResult:
        raise RuntimeError("bad epicenter")

    monkeypatch.setattr(tasks, "run_simulation", fail)
    compute_job_id = await _submit(simulation_id)
    await _worker(queue).drain(timeout=60)

    failed_row = await _queue_row(compute_job_id)
    assert failed_row["state"] == "failed"
    assert (await repository.get_job_status(simulation_id))["status"] == "failed"

    (tmp_path / "jobs" / simulation_id).mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(
        tasks, "run_simulation", lambda _data, wd, **_kwargs: _result(wd)
    )
    monkeypatch.setattr(
        output_store,
        "upload_simulation_result",
        lambda **_kwargs: ("results", "simulations/x/metadata.json"),
    )
    retried = await Admin(queue.pool, schema=queue.schema).retry_job(failed_row["id"])
    assert retried.state == "pending"

    await _worker(queue).drain(timeout=60)

    assert (await _queue_row(compute_job_id))["state"] == "succeeded"
    assert (await repository.get_job_status(simulation_id))["status"] == "completed"


@pytest.mark.asyncio
async def test_a_stand_down_is_not_counted_as_a_failed_job(
    queue: Queue, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A refused write must not look like a broken simulation to rqueue."""
    simulation_id = str(uuid.uuid4())
    monkeypatch.setattr(tasks, "JOBS_DIR", tmp_path / "jobs")
    compute_job_id = await _submit(simulation_id)

    def superseded(*_args: Any, on_progress: Any, **_kwargs: Any) -> SimulationResult:
        asyncio.run(_take_over(compute_job_id, uuid.UUID(simulation_id)))
        on_progress("Processing tsunami", {"step": "tsunami"})
        pytest.fail("the kernel must not continue past a refused write")

    monkeypatch.setattr(tasks, "run_simulation", superseded)
    await _worker(queue).drain(timeout=60)

    row = await _queue_row(compute_job_id)
    assert row["state"] == "cancelled"
    assert row["error_type"] == "Cancelled"
    assert "no longer owns this job" in row["error_message"]

    await tasks.reconcile_terminal_jobs(grace=timedelta(0))
    assert (await repository.get_job_status(simulation_id))["status"] == "failed"


async def _take_over(compute_job_id: uuid.UUID, simulation_id: uuid.UUID) -> None:
    """Claim the compute row and the queue row for a later attempt.

    Reconciliation skips a compute row owned by an attempt newer than its queue
    row, so moving only the compute side would hide the job from the pass.
    """
    connection = await asyncpg.connect(db_module.COMPUTE_DATABASE_URL)
    try:
        async with connection.transaction():
            await connection.execute(
                "UPDATE compute.jobs SET owner_attempt = $2 WHERE id = $1",
                compute_job_id,
                _TAKEOVER_ATTEMPT,
            )
            await connection.execute(
                f"UPDATE {COMPUTE_QUEUE_SCHEMA}.jobs "  # noqa: S608
                "SET attempt = $2, max_attempts = GREATEST(max_attempts, $2) "
                "WHERE payload->>'compute_job_id' = $1",
                str(compute_job_id),
                _TAKEOVER_ATTEMPT,
            )
    finally:
        await connection.close()
