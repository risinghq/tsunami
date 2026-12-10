"""Routes a remote worker runs simulations through.

The API leases a job to the worker as the queue's consumer and fences every
later call twice: on the lease token, which pgjob checks, and on the attempt
in `compute.jobs.owner_attempt`, which the repository checks. A worker whose
lease lapsed, or whose job another worker took over, gets 409 and stops.

Outputs do not pass through the API. The worker PUTs each file to a presigned
URL, and `complete` checks that every file it names is in the bucket before it
records the result.
"""

import asyncio
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Annotated

import asyncpg
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse
from pgjob import JobState, Lease

from api.core import repository, workers
from api.core.broker import Broker, get_broker
from api.core.db import JobRow, transient_connection_errors
from api.core.storage import content_encoding, output_store
from api.core.tasks import RUN_SIMULATION, TRANSIENT_RETRY, decode_payload
from api.schemas import (
    ClaimedJob,
    ClaimRequest,
    CompletionReport,
    FailureRecorded,
    FailureReport,
    HeartbeatResponse,
    LeaseHeld,
    ProgressReport,
    UploadRequest,
    UploadTarget,
    UploadTargets,
)
from api.worker_routes import require_worker
from tsdhn.domain import EarthquakeInput, JobStatus
from tsdhn.engine import OUTPUT_SPECS, OutputSpec

__all__ = ["Timing", "lease_lost", "router", "timing"]

router = APIRouter(prefix="/api/v1/worker/jobs", tags=["worker"])


@dataclass(frozen=True)
class Timing:
    """How long leases last, how long a claim waits, and when a retry runs."""

    # A remote worker heartbeats over the internet, so the lease allows a few
    # missed beats. A worker should beat every `lease_seconds / 4`.
    lease_seconds: float = 120.0
    # The wait stays under common proxy idle timeouts.
    claim_wait_seconds: float = 20.0
    claim_poll_seconds: float = 1.5
    # Seconds before attempt N's transient failure runs again.
    retry_backoff: Callable[[int], float] = TRANSIENT_RETRY.backoff_seconds


def timing() -> Timing:
    return Timing()


UPLOAD_URL_TTL = timedelta(hours=1)

_SPECS: dict[str, OutputSpec] = {spec.name: spec for spec in OUTPUT_SPECS}

RemoteWorker = Annotated[workers.RemoteWorker, Depends(require_worker)]
RouteTiming = Annotated[Timing, Depends(timing)]


def _broker() -> Broker:
    broker = get_broker()
    if broker is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="This API does not serve remote workers",
        )
    return broker


ActiveBroker = Annotated[Broker, Depends(_broker)]


def _queue_worker_id(worker: workers.RemoteWorker) -> str:
    return f"remote:{worker['id']}"


_LEASE_LOST = "This worker no longer holds the job; stop running it"


def _lease_lost() -> HTTPException:
    return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=_LEASE_LOST)


async def lease_lost(_request: Request, _exc: Exception) -> JSONResponse:
    """Answer 409 to a call whose lease token stopped being current mid-route."""
    return JSONResponse(
        status_code=status.HTTP_409_CONFLICT, content={"detail": _LEASE_LOST}
    )


@router.post(
    "/claim",
    response_model=ClaimedJob,
    responses={204: {"description": "No job arrived during the wait"}},
)
async def claim(
    req: ClaimRequest, worker: RemoteWorker, broker: ActiveBroker, timing: RouteTiming
) -> ClaimedJob | Response:
    """Lease the next simulation, waiting up to `claim_wait_seconds` for one."""
    await workers.record_seen(
        worker["id"], host=req.host, image_digest=req.image_digest
    )
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timing.claim_wait_seconds
    while True:
        claimed = await _claim_once(broker, worker, timing)
        if claimed is not None:
            return claimed
        if loop.time() >= deadline:
            return Response(status_code=status.HTTP_204_NO_CONTENT)
        await asyncio.sleep(timing.claim_poll_seconds)


async def _claim_once(
    broker: Broker, worker: workers.RemoteWorker, timing: Timing
) -> ClaimedJob | None:
    async with broker.acquire() as conn:
        # Nothing else returns a lapsed remote lease to the queue when no
        # local worker runs, so each look does it first.
        await broker.queue.recover_expired_leases(conn)
        leases = await broker.queue.claim(
            conn,
            worker_id=_queue_worker_id(worker),
            tasks=[RUN_SIMULATION],
            limit=1,
            lease_seconds=timing.lease_seconds,
        )
    for lease in leases:
        claimed = await _start(broker, lease, worker, timing)
        if claimed is not None:
            return claimed
    return None


async def _start(
    broker: Broker, lease: Lease, worker: workers.RemoteWorker, timing: Timing
) -> ClaimedJob | None:
    """Mark the leased job running for this worker, or settle the lease.

    Returns None when the job is not this attempt's to run: its payload is
    broken, its row is gone, it already completed, or a newer attempt owns it.
    """
    queue = broker.queue
    async with broker.acquire() as conn:
        try:
            compute_job_id = decode_payload(lease.job.payload)
        except (KeyError, TypeError, ValueError) as e:
            await queue.fail(
                conn,
                lease,
                error_type=type(e).__name__,
                message=str(e),
                retry=False,
            )
            return None
        row = await repository.fetch_by_id(conn, compute_job_id)
        if row is None:
            await queue.fail(
                conn,
                lease,
                error_type="UnknownComputeJob",
                message=f"Unknown compute job {compute_job_id}",
                retry=False,
            )
            return None
        started = await repository.mark_started(
            conn,
            compute_job_id,
            row["simulation_id"],
            lease.job.attempt,
            remote_worker_id=worker["id"],
        )
        if not started:
            await _stand_down(conn, broker, lease, compute_job_id)
            return None
    return ClaimedJob(
        job_id=lease.job.id,
        lease_token=lease.token,
        attempt=lease.job.attempt,
        lease_seconds=timing.lease_seconds,
        compute_job_id=compute_job_id,
        simulation_id=row["simulation_id"],
        model=row["model"],
        input=EarthquakeInput(**row["input_params"]),
    )


async def _stand_down(
    conn: asyncpg.Connection, broker: Broker, lease: Lease, compute_job_id: uuid.UUID
) -> None:
    """End a lease whose job this attempt may not run.

    A redelivered completed job succeeds again; any other is cancelled.
    """
    current = await repository.fetch_by_id(conn, compute_job_id)
    if current is not None and current["status"] == JobStatus.COMPLETED.value:
        await broker.queue.complete(conn, lease)
        return
    await broker.queue.cancel(
        conn,
        lease,
        reason=f"Attempt {lease.job.attempt} does not own compute job {compute_job_id}",
    )


async def _held(
    conn: asyncpg.Connection,
    broker: Broker,
    job_id: uuid.UUID,
    token: uuid.UUID,
    worker: workers.RemoteWorker,
) -> tuple[Lease, JobRow]:
    """The lease this worker holds on `job_id` and the job row it runs.

    Raises 409 when the token is stale or names another worker's lease.
    """
    lease = await broker.queue.lease(conn, job_id=job_id, token=token)
    if lease.job.worker_id != _queue_worker_id(worker):
        raise _lease_lost()
    row = await repository.fetch_by_id(conn, decode_payload(lease.job.payload))
    if row is None:
        raise _lease_lost()
    return lease, row


@router.post("/{job_id}/heartbeat", response_model=HeartbeatResponse)
async def heartbeat(
    job_id: uuid.UUID,
    req: LeaseHeld,
    worker: RemoteWorker,
    broker: ActiveBroker,
    timing: RouteTiming,
) -> HeartbeatResponse:
    """Extend the lease by `lease_seconds`."""
    async with broker.acquire() as conn:
        lease, _row = await _held(conn, broker, job_id, req.lease_token, worker)
        cancel_requested = await broker.queue.heartbeat(
            conn, lease, lease_seconds=timing.lease_seconds
        )
    return HeartbeatResponse(
        cancel_requested=cancel_requested, lease_seconds=timing.lease_seconds
    )


@router.post("/{job_id}/progress", status_code=status.HTTP_204_NO_CONTENT)
async def progress(
    job_id: uuid.UUID, req: ProgressReport, worker: RemoteWorker, broker: ActiveBroker
) -> None:
    """Publish one progress update to the job's watchers."""
    details = req.model_dump(
        mode="json", include={"step", "step_index", "total_steps"}, exclude_none=True
    )
    # `record_progress` publishes a result only when its key is present.
    if req.calculation is not None:
        details["calculation"] = req.calculation.model_dump(mode="json")
    if req.travel_times is not None:
        details["travel_times"] = req.travel_times.model_dump(mode="json")
    async with broker.acquire() as conn:
        lease, row = await _held(conn, broker, job_id, req.lease_token, worker)
        written = await repository.record_progress(
            conn,
            row["id"],
            row["simulation_id"],
            req.message,
            details,
            lease.job.attempt,
        )
    if not written:
        raise _lease_lost()


def _specs(names: list[str]) -> list[OutputSpec]:
    """The catalogue entries `names` refers to, in catalogue order."""
    unknown = sorted(set(names) - _SPECS.keys())
    if unknown:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Unknown outputs: {', '.join(unknown)}",
        )
    return [spec for spec in OUTPUT_SPECS if spec.name in names]


def _stored(
    simulation_id: uuid.UUID, specs: list[OutputSpec]
) -> list[repository.StoredOutput]:
    return repository.stored_outputs(
        str(simulation_id),
        [(spec.name, spec.filename, spec.content_type) for spec in specs],
    )


@router.post("/{job_id}/uploads", response_model=UploadTargets)
async def uploads(
    job_id: uuid.UUID, req: UploadRequest, worker: RemoteWorker, broker: ActiveBroker
) -> UploadTargets:
    """Presign a PUT for each named `object` output."""
    specs = _specs(req.outputs)
    kept = sorted(spec.name for spec in specs if spec.storage != "object")
    if kept:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Outputs kept with the job, not uploaded: {', '.join(kept)}",
        )
    async with broker.acquire() as conn:
        _lease, row = await _held(conn, broker, job_id, req.lease_token, worker)
    expires_at = (datetime.now(UTC) + UPLOAD_URL_TTL).isoformat()
    targets = []
    for spec, stored in zip(specs, _stored(row["simulation_id"], specs), strict=True):
        url = await asyncio.to_thread(
            output_store.presigned_upload_url, stored["key"], ttl=UPLOAD_URL_TTL
        )
        targets.append(
            UploadTarget(
                name=spec.name,
                url=url,
                content_type=spec.content_type,
                content_encoding=content_encoding(spec.content_type),
                expires_at=expires_at,
            )
        )
    return UploadTargets(uploads=targets)


@router.post("/{job_id}/complete", status_code=status.HTTP_204_NO_CONTENT)
async def complete(
    job_id: uuid.UUID,
    req: CompletionReport,
    worker: RemoteWorker,
    broker: ActiveBroker,
) -> None:
    """Record the finished run and end the lease, in one transaction."""
    specs = _specs(req.outputs)
    absent = sorted(
        spec.name for spec in OUTPUT_SPECS if spec.required and spec not in specs
    )
    if absent:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Required outputs missing: {', '.join(absent)}",
        )
    documents = {spec.name for spec in specs if spec.storage == "document"}
    if set(req.documents) != documents:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="documents must hold exactly the named document outputs: "
            + ", ".join(sorted(documents)),
        )
    async with broker.acquire() as conn:
        _lease, row = await _held(conn, broker, job_id, req.lease_token, worker)
    simulation_id = row["simulation_id"]
    outputs = _stored(simulation_id, specs)
    missing = await asyncio.to_thread(
        output_store.missing_objects,
        [output["key"] for output in outputs if "key" in output],
    )
    if missing:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Outputs not uploaded: {', '.join(missing)}",
        )

    finished_at = datetime.now().astimezone()
    calculation = req.calculation.model_dump(mode="json")
    travel_times = req.travel_times.model_dump(mode="json")
    manifest = repository.result_manifest(
        row,
        calculation=calculation,
        travel_times=travel_times,
        outputs=outputs,
        finished_at=finished_at,
    )
    location = await asyncio.to_thread(
        output_store.put_manifest, str(simulation_id), manifest
    )

    async with (
        broker.acquire() as conn,
        transient_connection_errors(conn),
        conn.transaction(),
    ):
        lease, row = await _held(conn, broker, job_id, req.lease_token, worker)
        recorded = await repository.record_completion(
            conn,
            row,
            calculation=calculation,
            travel_times=travel_times,
            documents=req.documents,
            outputs=outputs,
            result_location=location,
            finished_at=finished_at,
            attempt=lease.job.attempt,
        )
        if not recorded:
            # The row finished by another path. The lease lapses, and the
            # next claim's stand-down settles the queue job.
            raise _lease_lost()
        await broker.queue.complete(conn, lease)


@router.post("/{job_id}/fail", response_model=FailureRecorded)
async def fail(
    job_id: uuid.UUID,
    req: FailureReport,
    worker: RemoteWorker,
    broker: ActiveBroker,
    timing: RouteTiming,
) -> FailureRecorded:
    """End the attempt with an error. A transient one is retried while attempts last."""
    async with (
        broker.acquire() as conn,
        transient_connection_errors(conn),
        conn.transaction(),
    ):
        lease, row = await _held(conn, broker, job_id, req.lease_token, worker)
        step = await repository.get_current_step(conn, row["id"])
        retry_at = datetime.now(UTC) + timedelta(
            seconds=timing.retry_backoff(lease.job.attempt)
        )
        job = await broker.queue.fail(
            conn,
            lease,
            error_type=req.error_type,
            message=req.message,
            retry=req.transient,
            retry_at=retry_at,
        )
        will_retry = job.state == JobState.PENDING
        await repository.record_failure(
            conn,
            row["id"],
            row["simulation_id"],
            req.error_type,
            step=step,
            will_retry=will_retry,
            attempt=lease.job.attempt,
        )
    return FailureRecorded(will_retry=will_retry)
