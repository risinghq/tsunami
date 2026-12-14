"""Read and write the compute service's job state.

JSON columns are written as `$n::text::jsonb` and read back with an explicit
`::text` cast, then decoded with `json.loads`. asyncpg has no `Jsonb` wrapper,
and whether a connection carries a jsonb codec depends on who configured it.
Casting on both sides behaves the same either way.
"""

import json
import logging
import uuid
from datetime import datetime, timedelta
from typing import Any, cast

import anyio
import asyncpg

from api.core.db import (
    JobRow,
    acquire,
    is_pool_open,
    notify_channel,
    transient_connection_errors,
)
from api.core.errors import OutputsExpiredError, TransientInfraError
from api.core.lifecycle import JOB_ID_RE, TERMINAL_STATUSES
from api.core.storage import iso, output_store
from tsdhn.domain import EarthquakeInput, JobStatus, Model
from tsdhn.engine import SPECS_BY_NAME, SimulationOutputs, SimulationResult

__all__ = [
    "StoredOutput",
    "admin_overview",
    "complete_job",
    "create_or_get_job",
    "fetch_by_id",
    "get_current_step",
    "get_document",
    "get_documents",
    "get_job_status",
    "get_outputs",
    "is_database_connected",
    "list_abandoned_work_dirs",
    "list_job_statuses",
    "list_jobs_with_expired_outputs",
    "mark_outputs_expired",
    "mark_started",
    "oldest_queued_age_seconds",
    "reconcile_terminal_jobs",
    "record_completion",
    "record_failure",
    "record_progress",
    "result_manifest",
    "stored_outputs",
]

logger = logging.getLogger(__name__)

StoredOutput = dict[str, str]

# These details are safe to show to researchers.
FAILED_JOB_DETAILS = "Pipeline failed - check error logs"
RECONCILED_JOB_DETAILS = "Failed - reconciled from the task queue"

# The queue's `error_type` is an exception class name, the same shape
# `_public_error` exposes, so it is safe to show.
RECONCILED_ERROR = (
    "Simulation stopped without reporting a result; "
    "status reconciled from the task queue (%s)"
)

# `succeeded` is absent because the queue records it only after `complete_job`
# committed compute.jobs.
QUEUE_GAVE_UP = ("failed", "cancelled")

_JSON_COLUMNS = ("input_params", "calculation", "travel_times", "outputs")

_COLUMNS = """
  id, simulation_id, status, model, input_params::text AS input_params, details, step,
  step_index, total_steps, calculation::text AS calculation,
  travel_times::text AS travel_times, outputs::text AS outputs, error,
  created_at, updated_at, started_at, finished_at, outputs_expired_at,
  remote_worker_id
"""


def _sql(template: str) -> str:
    return template.format(columns=_COLUMNS)


SELECT_BY_SIMULATION_ID = _sql(
    "SELECT {columns} FROM compute.jobs WHERE simulation_id = $1"
)
SELECT_BY_SIMULATION_IDS = _sql(
    "SELECT {columns} FROM compute.jobs WHERE simulation_id = ANY($1::uuid[])"
)
SELECT_BY_ID = _sql("SELECT {columns} FROM compute.jobs WHERE id = $1")

INSERT_JOB_SQL = _sql(
    """
    INSERT INTO compute.jobs (id, simulation_id, status, input_params, details, model)
    VALUES ($1, $2, $3, $4::text::jsonb, $5, $6)
    ON CONFLICT (simulation_id) DO NOTHING
    RETURNING {columns}
    """
)


def as_uuid(value: str) -> uuid.UUID:
    try:
        return uuid.UUID(value, version=4)
    except ValueError as e:
        raise ValueError("Invalid or unknown job ID") from e


def _model_dump(data: EarthquakeInput) -> dict[str, Any]:
    dumped: object = data.model_dump(mode="json")
    if not isinstance(dumped, dict):
        raise TypeError("EarthquakeInput did not dump to a JSON object")
    return cast(dict[str, Any], dumped)


def _decode(record: asyncpg.Record | None) -> JobRow | None:
    """Turn one selected row into a plain mapping with JSON already parsed."""
    if record is None:
        return None
    row: JobRow = dict(record)
    for column in _JSON_COLUMNS:
        encoded = row.get(column)
        if isinstance(encoded, str):
            row[column] = json.loads(encoded)
    return row


async def _notify(conn: asyncpg.Connection, simulation_id: uuid.UUID) -> None:
    """Notify listeners of `simulation_id`. Delivery waits for the commit."""
    await conn.execute(f"NOTIFY {notify_channel(simulation_id)}")


def status_from_row(row: JobRow) -> dict[str, Any]:
    status = str(row["status"])
    outputs = row["outputs"] or []
    return {
        "status": status,
        "details": row["details"],
        "step": row["step"],
        "step_index": row["step_index"],
        "total_steps": row["total_steps"],
        "calculation": row["calculation"],
        "travel_times": row["travel_times"],
        "error": row["error"],
        "created_at": iso(row["created_at"]),
        "started_at": iso(row["started_at"]),
        "finished_at": iso(row["finished_at"]),
        "outputs": [output["name"] for output in outputs],
        "outputs_expired_at": iso(row["outputs_expired_at"]),
    }


def _public_error(error_type: str, step: str | None) -> str:
    """The user-facing error stored in compute.jobs.error.

    Raw exception messages embed server filesystem paths (jobs dir, model
    locations), so only the exception class and failed step are exposed;
    the full traceback stays in the worker logs.
    """
    if step:
        return f"Simulation failed at step '{step}' ({error_type})"
    return f"Simulation failed ({error_type})"


async def fetch_by_id(conn: asyncpg.Connection, job_id: uuid.UUID) -> JobRow | None:
    async with transient_connection_errors(conn):
        return _decode(await conn.fetchrow(SELECT_BY_ID, job_id))


async def create_or_get_job(
    *,
    data: EarthquakeInput,
    simulation_id: str,
    defer: Any,
    model: Model,
) -> dict[str, Any]:
    """Insert a job and enqueue it in one transaction.

    `defer` is awaited with the open connection and the new compute job id,
    which keeps this module independent of the queue implementation. Raises
    `ValueError` when the simulation id exists with a different input or
    model. Returns the existing job's status when both match.
    """
    simulation_uuid = as_uuid(simulation_id)
    input_params = _model_dump(data)

    async with acquire() as conn, conn.transaction():
        compute_job_id = uuid.uuid4()
        inserted = _decode(
            await conn.fetchrow(
                INSERT_JOB_SQL,
                compute_job_id,
                simulation_uuid,
                JobStatus.QUEUED.value,
                json.dumps(input_params),
                "Queued for simulation worker",
                model,
            )
        )

        if inserted is None:
            existing = _decode(
                await conn.fetchrow(SELECT_BY_SIMULATION_ID, simulation_uuid)
            )
            if existing is None:
                raise RuntimeError("Compute job was not persisted")
            if existing["input_params"] != input_params or existing["model"] != model:
                raise ValueError("Job id already exists with different input")
            return status_from_row(existing)

        await defer(conn, compute_job_id)
        return status_from_row(inserted)


async def get_job_status(simulation_id: str) -> dict[str, Any]:
    simulation_uuid = as_uuid(simulation_id)
    async with acquire() as conn:
        row = _decode(await conn.fetchrow(SELECT_BY_SIMULATION_ID, simulation_uuid))
    if row is None:
        raise ValueError("Invalid or unknown job ID")
    return status_from_row(row)


async def list_job_statuses(simulation_ids: list[uuid.UUID]) -> list[dict[str, Any]]:
    """The status of each known job, with its simulation id, in no set order."""
    async with acquire() as conn:
        rows = [
            _decode(record)
            for record in await conn.fetch(SELECT_BY_SIMULATION_IDS, simulation_ids)
        ]
    return [
        {"simulation_id": str(row["simulation_id"]), **status_from_row(row)}
        for row in rows
        if row is not None
    ]


async def get_outputs(simulation_id: str) -> list[StoredOutput]:
    """Return the outputs recorded with a completed job.

    Raise `OutputsExpiredError` after retention deletes them.
    """
    simulation_uuid = as_uuid(simulation_id)
    async with acquire() as conn:
        row = await conn.fetchrow(
            """
            SELECT status, outputs::text AS outputs, outputs_expired_at
            FROM compute.jobs
            WHERE simulation_id = $1
            """,
            simulation_uuid,
        )
    if row is None:
        raise ValueError("Invalid or unknown job ID")
    if row["outputs_expired_at"] is not None:
        raise OutputsExpiredError(row["outputs_expired_at"])
    if row["status"] != JobStatus.COMPLETED.value:
        return []
    return cast(list[StoredOutput], json.loads(row["outputs"]))


async def get_document(simulation_id: str, name: str) -> str | None:
    """The JSON text of a job's `document` or `result` output `name`, or None."""
    async with acquire() as conn:
        return cast(
            str | None,
            await conn.fetchval(
                """
                SELECT (CASE $2
                  WHEN 'calculation' THEN calculation
                  WHEN 'travel_times_json' THEN travel_times
                  ELSE documents -> $2
                END)::text
                FROM compute.jobs
                WHERE simulation_id = $1
                """,
                as_uuid(simulation_id),
                name,
            ),
        )


async def get_documents(simulation_id: str) -> dict[str, Any]:
    """A job's `document` outputs by name; empty for an unknown job."""
    async with acquire() as conn:
        documents = await conn.fetchval(
            "SELECT documents::text FROM compute.jobs WHERE simulation_id = $1",
            as_uuid(simulation_id),
        )
    return cast(dict[str, Any], json.loads(documents)) if documents else {}


async def list_quakes() -> list[dict[str, Any]]:
    """Every quake summary, newest earthquake first."""
    async with acquire() as conn:
        rows = await conn.fetch(
            "SELECT summary::text FROM compute.quakes ORDER BY origin DESC"
        )
    return [json.loads(row[0]) for row in rows]


async def get_quake(number: int) -> tuple[dict[str, Any], dict[str, Any]] | None:
    """A quake's summary and its map documents by file name, or None."""
    async with acquire() as conn:
        row = await conn.fetchrow(
            "SELECT summary::text, documents::text FROM compute.quakes"
            " WHERE number = $1",
            number,
        )
    if row is None:
        return None
    return json.loads(row[0]), json.loads(row[1])


async def put_quake(
    number: int, summary: dict[str, Any], documents: dict[str, Any]
) -> None:
    async with acquire() as conn:
        await conn.execute(
            """
            INSERT INTO compute.quakes (number, origin, summary, documents)
            VALUES ($1, $2, $3::jsonb, $4::jsonb)
            ON CONFLICT (number) DO UPDATE SET
              origin = EXCLUDED.origin,
              summary = EXCLUDED.summary,
              documents = EXCLUDED.documents,
              updated_at = now()
            """,
            number,
            summary["origin"],
            json.dumps(summary),
            json.dumps(documents),
        )


async def list_forecasts() -> list[dict[str, Any]]:
    """Every forecast summary, newest earthquake first."""
    async with acquire() as conn:
        rows = await conn.fetch(
            "SELECT summary::text FROM compute.forecasts ORDER BY origin DESC"
        )
    return [json.loads(row[0]) for row in rows]


async def get_forecast(event: str) -> dict[str, Any] | None:
    async with acquire() as conn:
        summary = await conn.fetchval(
            "SELECT summary::text FROM compute.forecasts WHERE event = $1", event
        )
    return cast(dict[str, Any], json.loads(summary)) if summary else None


async def put_forecast(summary: dict[str, Any]) -> None:
    async with acquire() as conn:
        await conn.execute(
            """
            INSERT INTO compute.forecasts (event, origin, summary)
            VALUES ($1, $2, $3::jsonb)
            ON CONFLICT (event) DO UPDATE SET
              origin = EXCLUDED.origin,
              summary = EXCLUDED.summary,
              updated_at = now()
            """,
            summary["event"],
            summary["origin"],
            json.dumps(summary),
        )


async def get_current_step(conn: asyncpg.Connection, job_uuid: uuid.UUID) -> str | None:
    async with transient_connection_errors(conn):
        row = await conn.fetchrow(
            "SELECT step FROM compute.jobs WHERE id = $1", job_uuid
        )
    return str(row["step"]) if row and row["step"] else None


async def list_abandoned_work_dirs(cutoff: datetime) -> list[str]:
    """Return terminal job workspaces older than the retention cutoff."""
    async with acquire() as conn:
        rows = await conn.fetch(
            """
            SELECT simulation_id FROM compute.jobs
            WHERE status = ANY($1::text[])
              AND finished_at IS NOT NULL AND finished_at < $2
            """,
            [JobStatus.FAILED.value, JobStatus.COMPLETED.value],
            cutoff,
        )
    return [str(row["simulation_id"]) for row in rows]


async def list_jobs_with_expired_outputs(cutoff: datetime, limit: int) -> list[str]:
    """Return completed jobs that finished before `cutoff` and still hold files."""
    async with acquire() as conn:
        rows = await conn.fetch(
            """
            SELECT simulation_id FROM compute.jobs
            WHERE status = $1
              AND finished_at < $2
              AND outputs_expired_at IS NULL
            ORDER BY finished_at
            LIMIT $3
            """,
            JobStatus.COMPLETED.value,
            cutoff,
            limit,
        )
    return [str(row["simulation_id"]) for row in rows]


async def mark_outputs_expired(simulation_id: str) -> bool:
    """Record that a job's files are gone, and return whether this call did.

    The manifest is emptied in the same statement, so no reader is handed a key
    for a deleted object. A repeat finds the stamp set and changes nothing.
    """
    async with acquire() as conn, conn.transaction():
        stamped = await conn.fetchval(
            """
            UPDATE compute.jobs
            SET outputs = '[]'::jsonb, outputs_expired_at = now(),
                updated_at = now()
            WHERE simulation_id = $1
              AND status = $2
              AND outputs_expired_at IS NULL
            RETURNING id
            """,
            as_uuid(simulation_id),
            JobStatus.COMPLETED.value,
        )
        if stamped is None:
            return False
        await _notify(conn, as_uuid(simulation_id))
    return True


def _reconcile_sql(queue_schema: str) -> str:
    """Build the reconciliation statement for one queue schema.

    `queue_schema` is interpolated because PostgreSQL has no bind parameter for
    an identifier. Its only source is `pgjob.Queue.schema`, which pgjob
    validated when the queue was built.
    """
    # PostgreSQL may evaluate WHERE qualifiers in any order, and one malformed
    # `compute_job_id` would abort the whole cast. The cast therefore sits in a
    # MATERIALIZED CTE behind the regex, so a foreign payload is skipped.
    #
    # `gave_up` is a snapshot from statement start. An operator retry can claim
    # the compute row while the UPDATE waits on its lock. READ COMMITTED
    # re-checks `j.owner_attempt <= q.attempt` against that claim, so the pass
    # leaves a row a newer attempt owns.
    #
    # `GREATEST` keeps `owner_attempt` from moving backwards. A job cancelled
    # before its first lease has queue attempt 0 and a NULL `owner_attempt`.
    return f"""
        WITH gave_up AS MATERIALIZED (
            SELECT (payload->>'compute_job_id')::uuid AS compute_job_id,
                   state, error_type, finished_at, attempt
            FROM {queue_schema}.jobs
            WHERE queue = $4
              AND task = $5
              AND state = ANY($6::text[])
              AND finished_at < $7
              AND payload->>'compute_job_id' ~* $9
        )
        UPDATE compute.jobs AS j
        SET status = $1,
            details = $2,
            error = format($3::text, COALESCE(q.error_type, q.state)),
            finished_at = COALESCE(j.finished_at, q.finished_at, now()),
            owner_attempt = GREATEST(COALESCE(j.owner_attempt, 0), q.attempt),
            updated_at = now()
        FROM gave_up AS q
        WHERE j.id = q.compute_job_id
          AND j.status <> ALL($8::text[])
          AND (j.owner_attempt IS NULL OR j.owner_attempt <= q.attempt)
        RETURNING j.id, j.simulation_id
    """  # noqa: S608


async def reconcile_terminal_jobs(
    *, queue_schema: str, queue_name: str, task: str, cutoff: datetime
) -> list[uuid.UUID]:
    """Fail compute jobs the queue gave up on, and return their ids.

    A run normally writes its own outcome with `record_failure` or
    `complete_job`. Some paths end a job without that write: pgjob failing a
    job whose lease expired on its last attempt without calling the handler, a
    failure inside `complete_job` after the kernel finished, and an outage that
    also defeats `record_failure`. In each the queue row is terminal while
    compute.jobs is still unfinished.

    Only rows the queue gave up on and compute.jobs has not finished are
    touched. Repeating the pass, or running it on two workers at once, changes
    nothing the first pass did not, because the guard is evaluated under the
    row lock the UPDATE takes.

    The pass stamps `owner_attempt` with the queue's attempt. `mark_started`
    lets only a strictly newer attempt reclaim a failed row, so a wedged
    attempt that wakes up later cannot reopen the row while an operator retry
    can.
    """
    async with acquire() as conn, conn.transaction():
        rows = await conn.fetch(
            _reconcile_sql(queue_schema),
            JobStatus.FAILED.value,
            RECONCILED_JOB_DETAILS,
            RECONCILED_ERROR,
            queue_name,
            task,
            list(QUEUE_GAVE_UP),
            cutoff,
            TERMINAL_STATUSES,
            JOB_ID_RE,
        )
        # Same transaction as the update, so a watching SSE stream wakes only
        # for a state that has committed.
        for row in rows:
            await _notify(conn, row["simulation_id"])
    return [row["id"] for row in rows]


async def oldest_queued_age_seconds(*, queue_schema: str, queue_name: str) -> float:
    """Return the age of the oldest claimable pending job, or 0 when none waits.

    A job in retry backoff is not claimable and is excluded.
    """
    async with acquire() as conn:
        age = await conn.fetchval(
            f"""
            SELECT EXTRACT(EPOCH FROM now() - min(scheduled_at))
            FROM {queue_schema}.jobs
            WHERE queue = $1 AND state = 'pending' AND scheduled_at <= now()
            """,  # noqa: S608
            queue_name,
        )
    return round(float(age), 1) if age is not None else 0.0


# pgjob's readiness check treats a worker silent for a minute as gone.
WORKER_ONLINE_SECONDS = 60.0
# A heartbeat row outlives its worker. Older rows are a host long retired.
WORKER_LIST_WINDOW = timedelta(days=1)
RECENT_JOBS = 50


def _admin_workers_sql(queue_schema: str) -> str:
    """Each worker seen recently, with the compute jobs it holds now.

    `queue_schema` is interpolated for the reason `_reconcile_sql` gives. The
    cast sits behind the regex in a MATERIALIZED CTE for the same reason.
    """
    return f"""
        WITH leased AS MATERIALIZED (
            SELECT worker_id, (payload->>'compute_job_id')::uuid AS compute_job_id
            FROM {queue_schema}.jobs
            WHERE queue = $1
              AND state = 'leased'
              AND payload->>'compute_job_id' ~* $2
        )
        SELECT h.instance AS worker_id,
               h.updated_at AS last_seen_at,
               h.updated_at > now() - make_interval(secs => $3) AS online,
               c.simulation_id, c.model, c.step, c.started_at
        FROM {queue_schema}.runtime_heartbeats AS h
        LEFT JOIN leased AS l ON l.worker_id = h.instance
        LEFT JOIN compute.jobs AS c ON c.id = l.compute_job_id
        WHERE h.kind = 'worker'
          AND h.queue = $1
          AND h.updated_at > now() - $4::interval
        ORDER BY h.instance, c.started_at
    """  # noqa: S608


def _admin_recent_jobs_sql(queue_schema: str) -> str:
    """The newest compute jobs, each with the worker of its last attempt.

    The worker is NULL for a job never claimed, and for one whose queue row
    retention has purged.
    """
    return f"""
        WITH recent AS MATERIALIZED (
            SELECT id, simulation_id, status, model, step, error,
                   created_at, started_at, finished_at
            FROM compute.jobs
            ORDER BY created_at DESC
            LIMIT $3
        ),
        queued AS MATERIALIZED (
            SELECT id, (payload->>'compute_job_id')::uuid AS compute_job_id
            FROM {queue_schema}.jobs
            WHERE queue = $1
              AND payload->>'compute_job_id' ~* $2
        )
        SELECT r.*, last_attempt.worker_id
        FROM recent AS r
        LEFT JOIN LATERAL (
            SELECT a.worker_id
            FROM queued AS q
            JOIN {queue_schema}.job_attempts AS a ON a.job_id = q.id
            WHERE q.compute_job_id = r.id
            ORDER BY a.started_at DESC
            LIMIT 1
        ) AS last_attempt ON true
        ORDER BY r.created_at DESC
    """  # noqa: S608


_ADMIN_COUNTS_SQL = """
    SELECT
        count(*) FILTER (WHERE status = $1) AS queued,
        count(*) FILTER (WHERE status = $2) AS running,
        count(*) FILTER (WHERE status = $3 AND finished_at > now() - $5::interval)
            AS completed_last_day,
        count(*) FILTER (WHERE status = $4 AND finished_at > now() - $5::interval)
            AS failed_last_day
    FROM compute.jobs
"""


def _workers_from_rows(rows: list[asyncpg.Record]) -> list[dict[str, Any]]:
    """Fold one row per (worker, held job) into one entry per worker."""
    workers: dict[str, dict[str, Any]] = {}
    for row in rows:
        worker = workers.setdefault(
            row["worker_id"],
            {
                "worker_id": row["worker_id"],
                "last_seen_at": iso(row["last_seen_at"]),
                "online": row["online"],
                "jobs": [],
            },
        )
        if row["simulation_id"] is not None:
            worker["jobs"].append(
                {
                    "simulation_id": str(row["simulation_id"]),
                    "model": row["model"],
                    "step": row["step"],
                    "started_at": iso(row["started_at"]),
                }
            )
    return list(workers.values())


async def admin_overview(*, queue_schema: str, queue_name: str) -> dict[str, Any]:
    """Read the workers, the queue and the newest jobs for the admin page."""
    async with acquire() as conn, transient_connection_errors(conn):
        worker_rows = await conn.fetch(
            _admin_workers_sql(queue_schema),
            queue_name,
            JOB_ID_RE,
            WORKER_ONLINE_SECONDS,
            WORKER_LIST_WINDOW,
        )
        counts = await conn.fetchrow(
            _ADMIN_COUNTS_SQL,
            JobStatus.QUEUED.value,
            JobStatus.RUNNING.value,
            JobStatus.COMPLETED.value,
            JobStatus.FAILED.value,
            timedelta(days=1),
        )
        job_rows = await conn.fetch(
            _admin_recent_jobs_sql(queue_schema), queue_name, JOB_ID_RE, RECENT_JOBS
        )
    age = await oldest_queued_age_seconds(
        queue_schema=queue_schema, queue_name=queue_name
    )
    return {
        "workers": _workers_from_rows(list(worker_rows)),
        "queue": {**dict(counts or {}), "oldest_queued_age_seconds": age},
        "recent_jobs": [
            {
                "simulation_id": str(row["simulation_id"]),
                "status": row["status"],
                "model": row["model"],
                "step": row["step"],
                "error": row["error"],
                "worker_id": row["worker_id"],
                "created_at": iso(row["created_at"]),
                "started_at": iso(row["started_at"]),
                "finished_at": iso(row["finished_at"]),
            }
            for row in job_rows
        ],
    }


async def is_database_connected() -> bool:
    if not is_pool_open():
        return False
    try:
        async with acquire() as conn, transient_connection_errors(conn):
            await conn.execute("SELECT 1")
    except TransientInfraError:
        return False
    return True


async def mark_started(
    conn: asyncpg.Connection,
    job_uuid: uuid.UUID,
    simulation_id: uuid.UUID,
    attempt: int,
    *,
    remote_worker_id: uuid.UUID | None = None,
) -> bool:
    """Claim this row for `attempt` and return whether the claim was won.

    One statement takes ownership, refuses to reopen a finished job, and marks
    the job running. The claim is lost when a newer attempt owns the row or the
    job is `completed`. Delivery is at least once, so a completed job can come
    back, and re-running it would flip a finished row to `running` for every
    watcher.

    A `failed` row is refused only to an attempt that is not strictly newer
    than the row's owner, because two paths lead there and need opposite
    answers:

    - An operator restarts a failed job with `pgjob.Admin.retry_job`, which
      requeues the same row. The retry must be able to reclaim the failed
      compute row, or the whole simulation would run with every write rejected.
    - `reconcile_terminal_jobs` fails a row for a queue that gave up and stamps
      the attempt it failed. That attempt, a worker wedged past its lease, may
      wake up and reach here. Reopening the row would leave compute.jobs
      `running` under a queue row that says `failed`.

    Strict inequality separates them because pgjob's attempt counter only
    increases. `storage.lease_jobs` increments it on every claim, and
    `Admin.retry_job` raises `max_attempts` instead of resetting it.

    A reclaimed row has the previous attempt's `error` and `finished_at`
    cleared, because `status_from_row` returns both to clients beside the new
    `running`.

    `remote_worker_id` names the remote worker that holds the attempt, and is
    NULL for a worker on the main host.
    """
    # asyncpg autocommits each statement. The transaction keeps the NOTIFY with
    # its UPDATE, so no client wakes to an uncommitted state.
    async with transient_connection_errors(conn), conn.transaction():
        claimed = await conn.fetchval(
            """
            UPDATE compute.jobs
            SET status = $1, details = $2, owner_attempt = $3,
                remote_worker_id = $7, error = NULL, finished_at = NULL,
                started_at = COALESCE(started_at, now()), updated_at = now()
            WHERE id = $4
              AND (owner_attempt IS NULL OR owner_attempt <= $3)
              AND status <> $5
              AND (status <> $6 OR owner_attempt IS NULL OR owner_attempt < $3)
            RETURNING id
            """,
            JobStatus.RUNNING.value,
            "Simulation worker started",
            attempt,
            job_uuid,
            JobStatus.COMPLETED.value,
            JobStatus.FAILED.value,
            remote_worker_id,
        )
        if claimed is None:
            return False
        await _notify(conn, simulation_id)
    return True


async def record_progress(
    conn: asyncpg.Connection,
    job_uuid: uuid.UUID,
    simulation_id: uuid.UUID,
    message: str,
    details: dict[str, Any],
    attempt: int,
) -> bool:
    """Write one progress update fenced on owning the attempt.

    Returns whether the write landed. The kernel thread makes this write, and
    it can outlive its coroutine (see `api.core.tasks`). Two predicates in the
    same statement make that safe:

    - `owner_attempt = $9` refuses a superseded attempt.
    - `status <> ALL(TERMINAL_STATUSES)` refuses a finished job. An attempt
      that reconciliation failed is still the owner, so the attempt fence alone
      would let its stale write flip `failed` back to `running`.

    A refused write is normal, not an error.
    """
    calculation = details.get("calculation")
    travel_times = details.get("travel_times")
    async with transient_connection_errors(conn), conn.transaction():
        written = await conn.fetchval(
            """
            UPDATE compute.jobs
            SET status = $1,
                details = $2,
                step = COALESCE($3::text, step),
                step_index = COALESCE($4::integer, step_index),
                total_steps = COALESCE($5::integer, total_steps),
                calculation = COALESCE($6::text::jsonb, calculation),
                travel_times = COALESCE($7::text::jsonb, travel_times),
                updated_at = now()
            WHERE id = $8
              AND owner_attempt = $9
              AND status <> ALL($10::text[])
            RETURNING id
            """,
            JobStatus.RUNNING.value,
            message,
            details.get("step"),
            details.get("step_index"),
            details.get("total_steps"),
            json.dumps(calculation) if "calculation" in details else None,
            json.dumps(travel_times) if "travel_times" in details else None,
            job_uuid,
            attempt,
            TERMINAL_STATUSES,
        )
        if written is None:
            return False
        await _notify(conn, simulation_id)
    return True


async def record_failure(
    conn: asyncpg.Connection,
    job_uuid: uuid.UUID,
    simulation_id: uuid.UUID,
    error_type: str,
    *,
    step: str | None,
    will_retry: bool,
    attempt: int,
) -> None:
    """Record a failed run.

    When the exception will be retried this only updates `details` and leaves
    the status `running`, so an in-flight retry does not look terminal.

    Both statements carry the `owner_attempt` fence and skip a terminal row.
    The terminal guard matters because `complete_job` can fail after its UPDATE
    committed, since a connection lost at commit is ambiguous. The caller then
    reports a failure for a job that is finished.

    `error_type` is an exception class name. It is the only part of the error
    that users see.
    """
    async with transient_connection_errors(conn), conn.transaction():
        if will_retry:
            await conn.execute(
                "UPDATE compute.jobs SET details = $1, updated_at = now() "
                "WHERE id = $2 AND owner_attempt = $3 "
                "AND status <> ALL($4::text[])",
                f"Retrying after transient error ({error_type})",
                job_uuid,
                attempt,
                TERMINAL_STATUSES,
            )
        else:
            await conn.execute(
                """
                UPDATE compute.jobs
                SET status = $1, details = $2, error = $3,
                    finished_at = now(), updated_at = now()
                WHERE id = $4 AND owner_attempt = $5
                  AND status <> ALL($6::text[])
                """,
                JobStatus.FAILED.value,
                FAILED_JOB_DETAILS,
                _public_error(error_type, step),
                job_uuid,
                attempt,
                TERMINAL_STATUSES,
            )
        await _notify(conn, simulation_id)


def stored_outputs(
    simulation_id: str, files: list[tuple[str, str, str]]
) -> list[StoredOutput]:
    """Describe each `(name, filename, content_type)` as compute.jobs stores it.

    Only an `object` output has a storage `key`; the others live in the row.
    """
    stored: list[StoredOutput] = []
    for name, filename, content_type in files:
        output = {"name": name, "filename": filename, "content_type": content_type}
        if SPECS_BY_NAME[name].storage == "object":
            output["key"] = f"simulations/{simulation_id}/outputs/{filename}"
        stored.append(output)
    return stored


def result_manifest(
    row: JobRow,
    *,
    calculation: dict[str, Any],
    travel_times: dict[str, Any],
    outputs: list[StoredOutput],
    finished_at: datetime,
) -> dict[str, Any]:
    """The `metadata.json` stored beside a completed job's outputs."""
    return {
        "simulation_id": str(row["simulation_id"]),
        "compute_job_id": str(row["id"]),
        "status": JobStatus.COMPLETED.value,
        "created_at": iso(row["created_at"]),
        "started_at": iso(row["started_at"]),
        "finished_at": finished_at.isoformat(),
        "calculation": calculation,
        "travel_times": travel_times,
        "outputs": outputs,
    }


async def complete_job(
    conn: asyncpg.Connection, row: JobRow, result: SimulationResult, attempt: int
) -> bool:
    """Upload the result's objects, then record it with `record_completion`.

    Returns whether the completion was recorded. The upload has happened by
    the time the UPDATE runs, so a refused write leaves objects in object
    storage that compute.jobs does not point at.
    """
    now = datetime.now().astimezone()
    simulation_id = str(row["simulation_id"])
    calculation = result.calculation.model_dump(mode="json")
    travel_times = result.travel_times.model_dump(mode="json")
    documents = await anyio.to_thread.run_sync(result.outputs.documents)
    objects = SimulationOutputs(result.outputs.root, result.outputs.objects())
    outputs = stored_outputs(
        simulation_id,
        [
            (output.name, output.path.name, output.content_type)
            for output in result.outputs.files
        ],
    )
    metadata = result_manifest(
        row,
        calculation=calculation,
        travel_times=travel_times,
        outputs=outputs,
        finished_at=now,
    )
    # The storage client is blocking. Uploading on the event loop would stall every
    # other coroutine in the worker, heartbeats included.
    bucket, metadata_key = await anyio.to_thread.run_sync(
        lambda: output_store.upload_simulation_result(
            simulation_id=simulation_id,
            compute_job_id=str(row["id"]),
            outputs=objects,
            metadata=metadata,
        )
    )
    async with transient_connection_errors(conn), conn.transaction():
        return await record_completion(
            conn,
            row,
            calculation=calculation,
            travel_times=travel_times,
            documents=documents,
            outputs=outputs,
            result_location=(bucket, metadata_key),
            finished_at=now,
            attempt=attempt,
        )


async def record_completion(
    conn: asyncpg.Connection,
    row: JobRow,
    *,
    calculation: dict[str, Any],
    travel_times: dict[str, Any],
    documents: dict[str, Any],
    outputs: list[StoredOutput],
    result_location: tuple[str, str],
    finished_at: datetime,
    attempt: int,
) -> bool:
    """Commit an uploaded result's manifest with the terminal state.

    Returns whether the write landed. The caller holds the transaction, so a
    remote completion can commit the queue's `complete` with it.

    The UPDATE is fenced on `owner_attempt` and on the row not being terminal,
    as in `record_progress`. An attempt that reconciliation failed is still the
    owner, so without the status guard its late completion would flip the row
    to `completed` under a queue row that says `failed`.

    Refusing discards a real result. Recording it would leave the two systems
    permanently disagreeing with nothing left to reconcile them. The refusal is
    logged with the object location, because nothing in compute.jobs points
    at those objects.
    """
    bucket, metadata_key = result_location
    written = await conn.fetchval(
        """
        UPDATE compute.jobs
        SET status = $1, details = $2, calculation = $3::text::jsonb,
            travel_times = $4::text::jsonb, outputs = $5::text::jsonb,
            result_bucket = $6, result_key = $7, error = NULL,
            finished_at = $8, updated_at = now(), documents = $12::text::jsonb
        WHERE id = $9 AND owner_attempt = $10
          AND status <> ALL($11::text[])
        RETURNING id
        """,
        JobStatus.COMPLETED.value,
        "Simulation completed successfully",
        json.dumps(calculation),
        json.dumps(travel_times),
        json.dumps(outputs),
        bucket,
        metadata_key,
        finished_at,
        row["id"],
        attempt,
        TERMINAL_STATUSES,
        json.dumps(documents),
    )
    if written is None:
        logger.error(
            "Compute job %s is no longer attempt %d's to finish (a newer "
            "attempt owns it, or the queue already gave up on it and the "
            "row was reconciled); its result was uploaded to %s/%s but not "
            "recorded, and nothing in compute.jobs now points at it",
            row["id"],
            attempt,
            bucket,
            metadata_key,
        )
        return False
    await _notify(conn, row["simulation_id"])
    return True
