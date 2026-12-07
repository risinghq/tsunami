from uuid import UUID

from pydantic import BaseModel

from tsdhn.domain import (
    CalculationResponse,
    EarthquakeInput,
    Model,
    TsunamiTravelResponse,
)

__all__ = [
    "CalculationPreview",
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
