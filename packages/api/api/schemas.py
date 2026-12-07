from typing import Literal, Self
from uuid import UUID

from pydantic import BaseModel, model_validator

from tsdhn.domain import (
    CalculationResponse,
    EarthquakeInput,
    Mechanism,
    Model,
    TsunamiTravelResponse,
)

__all__ = [
    "AdminJob",
    "AdminOverview",
    "AdminQueue",
    "AdminWorker",
    "AdminWorkerJob",
    "CalculationPreview",
    "ForecastList",
    "ForecastSummary",
    "HealthStatus",
    "JobCreated",
    "JobRequest",
    "JobStatusResponse",
    "OutputList",
    "QuakeList",
    "QuakeSummary",
    "StoredOutput",
    "VersionInfo",
]


class CalculationPreview(BaseModel):
    """Preview data returned before committing to a queued simulation."""

    calculation: CalculationResponse
    travel_times: TsunamiTravelResponse


class JobRequest(BaseModel):
    simulation_id: UUID
    input: EarthquakeInput
    model: Model

    @model_validator(mode="after")
    def legacy_takes_no_mechanism(self) -> Self:
        # The legacy stages place their fault from the mecfoc table.
        if self.model == "legacy" and self.input.mechanism is not None:
            raise ValueError("the legacy model takes no mechanism")
        return self


class JobCreated(BaseModel):
    simulation_id: str
    status: str


class JobStatusResponse(BaseModel):
    simulation_id: str
    status: str
    details: str | None = None
    step: str | None = None
    step_index: int | None = None
    total_steps: int | None = None
    calculation: CalculationResponse | None = None
    travel_times: TsunamiTravelResponse | None = None
    error: str | None = None
    created_at: str | None = None
    started_at: str | None = None
    finished_at: str | None = None
    # Output names are public. Storage keys remain inside the compute service.
    outputs: list[str] = []
    # Set once retention has deleted the files. The job and its arrival times
    # stay readable.
    outputs_expired_at: str | None = None


class StoredOutput(BaseModel):
    name: str
    filename: str
    content_type: str


class OutputList(BaseModel):
    simulation_id: str
    outputs: list[StoredOutput]


class HealthStatus(BaseModel):
    status: str
    timestamp: str
    database_connected: bool
    storage_connected: bool
    # The age is zero when no job waits and null when the database is down.
    oldest_queued_age_seconds: float | None


class VersionInfo(BaseModel):
    name: str
    version: str


class QuakeSummary(BaseModel):
    """An earthquake IGP's accelerometers recorded, and its shaking map.

    `number` is IGP's event number. Depth is in metres and PGA in m/s².
    `stations` counts the stations IGP lists for the event and `records` the
    records the map is conditioned on. `files` names the map's files; it is
    empty when the map failed, and `error` says why.
    """

    number: int
    origin: str
    lon: float
    lat: float
    depth: float
    magnitude: float
    regime: str | None = None
    stations: int = 0
    records: int = 0
    largest_intensity: float | None = None
    largest_pga: float | None = None
    files: list[str] = []
    error: str | None = None
    mapped_at: str


class QuakeList(BaseModel):
    """Every mapped earthquake, newest first."""

    quakes: list[QuakeSummary]


Fault = Literal["usgs", "table"]


class ForecastSummary(BaseModel):
    """The tsunami forecast run on its own for a large offshore earthquake.

    `event` is the USGS event id. Depth is in kilometres. `fault` says where
    the fault plane came from: `usgs` for the moment tensor in `mechanism`,
    `table` for the mecfoc table's, used until USGS publishes one.
    `simulation_id` names the compute job. `files` names the forecast's
    outputs once the job completes; `error` says why a job failed.
    """

    event: str
    origin: str
    lon: float
    lat: float
    depth: float
    magnitude: float
    magnitude_type: str
    place: str
    fault: Fault
    mechanism: Mechanism | None = None
    simulation_id: str
    status: str
    calculation: CalculationResponse | None = None
    travel_times: TsunamiTravelResponse | None = None
    files: list[str] = []
    error: str | None = None
    updated_at: str


class ForecastList(BaseModel):
    """Every forecast, newest earthquake first."""

    forecasts: list[ForecastSummary]


class AdminWorkerJob(BaseModel):
    """A compute job a worker holds a lease on now."""

    simulation_id: str
    model: str
    step: str | None = None
    started_at: str | None = None


class AdminWorker(BaseModel):
    """A worker that sent a heartbeat in the last day.

    `online` is false once the worker has been silent for a minute, the
    staleness rqueue's readiness check uses.
    """

    worker_id: str
    last_seen_at: str
    online: bool
    jobs: list[AdminWorkerJob]


class AdminQueue(BaseModel):
    """Jobs waiting and running now, and those that finished in the last day."""

    queued: int
    running: int
    completed_last_day: int
    failed_last_day: int
    oldest_queued_age_seconds: float


class AdminJob(BaseModel):
    """One recent compute job. `worker_id` ran its last attempt."""

    simulation_id: str
    status: str
    model: str
    step: str | None = None
    error: str | None = None
    worker_id: str | None = None
    created_at: str
    started_at: str | None = None
    finished_at: str | None = None


class AdminOverview(BaseModel):
    workers: list[AdminWorker]
    queue: AdminQueue
    recent_jobs: list[AdminJob]
