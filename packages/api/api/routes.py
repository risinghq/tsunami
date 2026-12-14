import asyncio
import contextlib
import json
import logging
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from functools import lru_cache, partial
from typing import Any

import anyio
from fastapi import APIRouter, Depends, HTTPException, Response, status
from fastapi.responses import RedirectResponse, StreamingResponse

from api import __version__
from api.core import db, repository
from api.core.db import notify_channel
from api.core.errors import OutputsExpiredError
from api.core.queue import get_queue
from api.core.settings import OUTPUT_URL_TTL, SSE_MAX_DURATION
from api.core.storage import forecast_key, output_store, quake_key
from api.core.tasks import enqueue_simulation
from api.schemas import (
    AdminOverview,
    CalculationPreview,
    ForecastDetail,
    ForecastList,
    ForecastSummary,
    HealthStatus,
    JobCreated,
    JobDetail,
    JobList,
    JobQuery,
    JobRequest,
    JobStatusResponse,
    OutputList,
    QuakeDetail,
    QuakeList,
    QuakeSummary,
    StoredOutput,
    VersionInfo,
)
from api.security import require_compute_api_token
from tsdhn.calculator import TsunamiCalculator
from tsdhn.domain import EarthquakeInput, JobStatus
from tsdhn.engine import SPECS_BY_NAME

logger = logging.getLogger(__name__)

_TERMINAL = {JobStatus.COMPLETED.value, JobStatus.FAILED.value}

# Proxies may close an idle SSE connection without a keepalive.
_KEEPALIVE_SECONDS = 20.0


@lru_cache(maxsize=1)
def get_calculator() -> TsunamiCalculator:
    """Process-wide calculator. Model data loads once."""
    return TsunamiCalculator()


ops_router = APIRouter(prefix="/api/v1", tags=["ops"])
router = APIRouter(
    prefix="/api/v1",
    dependencies=[Depends(require_compute_api_token)],
    tags=["jobs"],
)


@ops_router.get(
    "/health",
    response_model=HealthStatus,
    responses={status.HTTP_503_SERVICE_UNAVAILABLE: {"model": HealthStatus}},
)
async def health(response: Response) -> HealthStatus:
    """Answer 200 when the database and storage answer, 503 when either does not.

    The body also reports the age of the oldest queued job. A long queue does
    not change the status: it is a reason to add a worker, not a failure.
    """
    database_connected = await repository.is_database_connected()
    storage_connected = await anyio.to_thread.run_sync(output_store.is_connected)
    healthy = database_connected and storage_connected
    if not healthy:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    queue_age = None
    if database_connected:
        queue = get_queue()
        try:
            queue_age = await repository.oldest_queued_age_seconds(
                queue_schema=queue.schema, queue_name=queue.name
            )
        except Exception:
            logger.warning("could not read the queue age", exc_info=True)
    return HealthStatus(
        status="healthy" if healthy else "degraded",
        timestamp=datetime.now(UTC).isoformat(),
        database_connected=database_connected,
        storage_connected=storage_connected,
        oldest_queued_age_seconds=queue_age,
    )


@router.get("/admin/overview", response_model=AdminOverview, tags=["admin"])
async def admin_overview() -> AdminOverview:
    """The workers, the queue and the newest jobs, for the operators' page."""
    queue = get_queue()
    overview = await repository.admin_overview(
        queue_schema=queue.schema, queue_name=queue.name
    )
    return AdminOverview.model_validate(overview)


@ops_router.get("/version", response_model=VersionInfo)
async def version() -> VersionInfo:
    return VersionInfo(name="tsdhn-api", version=__version__)


@router.post("/calculations", response_model=CalculationPreview)
async def create_calculation(data: EarthquakeInput) -> CalculationPreview:
    calculator = get_calculator()

    def compute() -> CalculationPreview:
        calculation = calculator.calculate_earthquake_parameters(data)
        travel_times = calculator.calculate_tsunami_travel_times(data)
        return CalculationPreview(calculation=calculation, travel_times=travel_times)

    return await anyio.to_thread.run_sync(compute)


@router.post(
    "/jobs",
    response_model=JobCreated,
    status_code=status.HTTP_201_CREATED,
)
async def create_job(req: JobRequest) -> JobCreated:
    simulation_id = str(req.simulation_id)
    try:
        job_status = await repository.create_or_get_job(
            data=req.input,
            simulation_id=simulation_id,
            defer=enqueue_simulation,
            model=req.model,
        )
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(e)
        ) from e
    except Exception as e:
        logger.exception("Job queuing failed")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to start simulation pipeline",
        ) from e

    return JobCreated(
        simulation_id=simulation_id,
        status=job_status["status"],
    )


@router.post("/jobs/query", response_model=JobList)
async def query_jobs(query: JobQuery) -> JobList:
    """Read many jobs at once. A POST, because a URL cannot hold hundreds of ids."""
    jobs = await repository.list_job_statuses(query.simulation_ids)
    return JobList(jobs=[JobStatusResponse(**job) for job in jobs])


@router.get("/jobs/{simulation_id}", response_model=JobDetail)
async def get_job(simulation_id: str) -> JobDetail:
    # Documents are read last: a completed job's documents never change, so a
    # job seen completed always arrives with them.
    job_status = await _job_status(simulation_id)
    documents = await repository.get_documents(simulation_id)
    return JobDetail(simulation_id=simulation_id, **job_status, documents=documents)


async def _outputs_or_error(simulation_id: str) -> list[repository.StoredOutput]:
    try:
        return await repository.get_outputs(simulation_id)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e)) from e
    except OutputsExpiredError as e:
        raise HTTPException(status_code=status.HTTP_410_GONE, detail=str(e)) from e


@router.get(
    "/jobs/{simulation_id}/outputs",
    response_model=OutputList,
    responses={status.HTTP_410_GONE: {"description": "Retention deleted the files"}},
)
async def list_outputs(simulation_id: str) -> OutputList:
    outputs = await _outputs_or_error(simulation_id)
    return OutputList(
        simulation_id=simulation_id,
        outputs=[
            StoredOutput(
                name=output["name"],
                filename=output["filename"],
                content_type=output["content_type"],
            )
            for output in outputs
        ],
    )


@router.get(
    "/jobs/{simulation_id}/outputs/{name}",
    status_code=status.HTTP_307_TEMPORARY_REDIRECT,
    response_class=RedirectResponse,
    responses={
        status.HTTP_200_OK: {"description": "A JSON output kept with the job"},
        status.HTTP_410_GONE: {"description": "Retention deleted the files"},
    },
)
async def get_output(simulation_id: str, name: str) -> Response:
    outputs = await _outputs_or_error(simulation_id)

    match = next((output for output in outputs if output["name"] == name), None)
    if match is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No output '{name}' for this job",
        )

    if "key" not in match:
        return await _document(simulation_id, name, match["filename"])
    # A job's outputs never change under their key.
    return await _download(match["key"], match["filename"], immutable=True)


async def _document(
    simulation_id: str, name: str, filename: str, *, immutable: bool = True
) -> Response:
    """Serve an output the job row keeps, as the JSON file it was written as.

    A forecast's documents are not immutable: a rerun replaces its job.
    """
    text = await repository.get_document(simulation_id, name)
    if text is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No output '{name}' for this job",
        )
    return _json_file(text, filename, immutable=immutable)


def _json_file(text: str, filename: str, *, immutable: bool) -> Response:
    """Answer with JSON text as the file it was written as."""
    return Response(
        content=text,
        media_type="application/geo+json"
        if filename.endswith(".geojson")
        else "application/json",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "private, max-age=3600, immutable"
            if immutable
            else "no-cache",
        },
    )


async def _download(
    key: str, filename: str, *, immutable: bool = False
) -> RedirectResponse:
    """Redirect to a signed URL for the file.

    The redirect may be cached for `OUTPUT_URL_TTL`, which the signed URL
    always outlives. An immutable file also tells the browser to keep the
    bytes for as long as that URL is handed out.
    """
    url = await anyio.to_thread.run_sync(
        partial(
            output_store.presigned_url,
            key,
            filename=filename,
            cache_control="private, max-age=3600, immutable" if immutable else None,
        )
    )
    return RedirectResponse(
        url=url,
        status_code=status.HTTP_307_TEMPORARY_REDIRECT,
        headers={"Cache-Control": f"private, max-age={OUTPUT_URL_TTL}"},
    )


async def _quake(number: int) -> QuakeDetail:
    found = await repository.get_quake(number)
    if found is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=f"No map of event {number}"
        )
    summary, documents = found
    return QuakeDetail(**summary, documents=documents)


@router.get("/quakes", response_model=QuakeList, tags=["quakes"])
async def list_quakes() -> QuakeList:
    quakes = await repository.list_quakes()
    return QuakeList(quakes=[QuakeSummary.model_validate(q) for q in quakes])


@router.get("/quakes/{number}", response_model=QuakeDetail, tags=["quakes"])
async def get_quake(number: int) -> QuakeDetail:
    return await _quake(number)


@router.put("/quakes/{number}", status_code=status.HTTP_204_NO_CONTENT, tags=["quakes"])
async def put_quake(number: int, quake: QuakeDetail) -> Response:
    """Publish a quake's map. Its grids must already be in object storage."""
    if quake.number != number:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"The body describes event {quake.number}, not {number}",
        )
    summary = quake.model_dump(mode="json", exclude={"documents"})
    await repository.put_quake(number, summary, quake.documents)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/quakes/{number}/files/{name}",
    status_code=status.HTTP_307_TEMPORARY_REDIRECT,
    response_class=RedirectResponse,
    responses={status.HTTP_200_OK: {"description": "A map file the row keeps"}},
    tags=["quakes"],
)
async def get_quake_file(number: int, name: str) -> Response:
    quake = await _quake(number)
    if name not in quake.files:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No file '{name}' in the map of event {number}",
        )
    if name in quake.documents:
        return _json_file(
            json.dumps(quake.documents[name], separators=(",", ":")),
            f"{number}-{name}",
            immutable=False,
        )
    return await _download(quake_key(number, name), f"{number}-{name}")


async def _forecast(event: str) -> ForecastSummary:
    forecast = await repository.get_forecast(event)
    if forecast is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No forecast of event {event}",
        )
    return ForecastSummary.model_validate(forecast)


@router.get("/forecasts", response_model=ForecastList, tags=["forecasts"])
async def list_forecasts() -> ForecastList:
    forecasts = await repository.list_forecasts()
    return ForecastList(
        forecasts=[ForecastSummary.model_validate(f) for f in forecasts]
    )


@router.put(
    "/forecasts/{event}", status_code=status.HTTP_204_NO_CONTENT, tags=["forecasts"]
)
async def put_forecast(event: str, forecast: ForecastSummary) -> Response:
    if forecast.event != event:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"The body describes event {forecast.event}, not {event}",
        )
    await repository.put_forecast(forecast.model_dump(mode="json"))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/forecasts/{event}", response_model=ForecastDetail, tags=["forecasts"])
async def get_forecast(event: str) -> ForecastDetail:
    forecast = await _forecast(event)
    documents = await repository.get_documents(forecast.simulation_id)
    return ForecastDetail(**forecast.model_dump(), documents=documents)


@router.get(
    "/forecasts/{event}/files/{name}",
    status_code=status.HTTP_307_TEMPORARY_REDIRECT,
    response_class=RedirectResponse,
    tags=["forecasts"],
)
async def get_forecast_file(event: str, name: str) -> Response:
    forecast = await _forecast(event)
    if name not in forecast.files:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No file '{name}' in the forecast of event {event}",
        )
    spec = SPECS_BY_NAME.get(name)
    if spec is not None and spec.storage != "object":
        return await _document(
            forecast.simulation_id, name, f"{event}-{name}", immutable=False
        )
    return await _download(forecast_key(event, name), f"{event}-{name}")


@router.get("/jobs/{simulation_id}/events")
async def job_events(simulation_id: str) -> StreamingResponse:
    """Stream job state changes from the job's Postgres notification channel."""
    try:
        simulation_uuid = repository.as_uuid(simulation_id)
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Invalid or unknown job ID",
        ) from e
    channel = notify_channel(simulation_uuid)

    async def stream() -> AsyncIterator[str]:
        try:
            job_status = await _job_status(simulation_id)
        except HTTPException:
            yield _sse_error("unknown job")
            return

        yield _sse_data(simulation_id, job_status)
        if job_status["status"] in _TERMINAL:
            return

        deadline = anyio.current_time() + SSE_MAX_DURATION
        # asyncpg delivers notifications to a callback. A one-slot queue only
        # signals a change, and the loop re-reads the status from the row.
        wakeups: asyncio.Queue[None] = asyncio.Queue(maxsize=1)

        def on_notify(
            _connection: object, _pid: int, _channel: str, _payload: object
        ) -> None:
            with contextlib.suppress(asyncio.QueueFull):
                wakeups.put_nowait(None)

        # Not a pooled connection. A stream can hold this for
        # `SSE_MAX_DURATION`, and a few watchers would drain the pool that every
        # other route shares.
        connection = await db.connect()
        try:
            await connection.add_listener(channel, on_notify)
            last = job_status
            while anyio.current_time() < deadline:
                notified = await _wait_for_notification(wakeups)

                # Read on every tick to cover notifications that race the wait.
                job_status = await _job_status(simulation_id)
                if job_status != last:
                    last = job_status
                    yield _sse_data(simulation_id, job_status)
                    if job_status["status"] in _TERMINAL:
                        return
                elif not notified:
                    yield ": keepalive\n\n"
        finally:
            await connection.close()

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"cache-control": "no-cache", "x-accel-buffering": "no"},
    )


async def _wait_for_notification(wakeups: asyncio.Queue[None]) -> bool:
    """Wait for one notification, or report the keepalive timeout instead."""
    try:
        async with asyncio.timeout(_KEEPALIVE_SECONDS):
            await wakeups.get()
    except TimeoutError:
        return False
    # Collapse a burst: one re-read covers every notification behind it.
    while not wakeups.empty():
        wakeups.get_nowait()
    return True


async def _job_status(simulation_id: str) -> dict[str, Any]:
    try:
        return await repository.get_job_status(simulation_id)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e)) from e


def _sse_data(simulation_id: str, job_status: dict[str, Any]) -> str:
    return f"data: {json.dumps({'simulation_id': simulation_id, **job_status})}\n\n"


def _sse_error(message: str) -> str:
    return f"event: error\ndata: {json.dumps({'error': message})}\n\n"
