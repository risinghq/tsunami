from typing import Literal
from uuid import UUID

from pydantic import BaseModel

from tsdhn.domain import (
    CalculationResponse,
    EarthquakeInput,
    Mechanism,
    Model,
    TsunamiTravelResponse,
)
from tsdhn.engine import JobKind

__all__ = [
    "ClaimedJob",
    "Fault",
    "ForecastSummary",
    "HeartbeatResponse",
    "QuakeSummary",
    "Source",
    "Trigger",
    "UploadTarget",
    "UploadTargets",
]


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


Fault = Literal["usgs", "table"]
Source = Literal["usgs", "igp"]


class Trigger(BaseModel):
    """Why the forecast ran: the catalogue that listed the earthquake, and the
    magnitude, depth in kilometres and distance to the sea in kilometres it
    passed the thresholds with. `sea` is 0 for an epicentre under the sea.
    """

    source: Source
    magnitude: float
    depth: float
    sea: float


class ForecastSummary(BaseModel):
    """The tsunami forecast run on its own for a large offshore or coastal
    earthquake.

    `event` is the USGS event id, or `igp{number}` for an earthquake only IGP
    lists. Depth is in kilometres. `fault` says where the fault plane came
    from: `usgs` for the moment tensor in `mechanism`, `table` for the mecfoc
    table's, used until USGS publishes one. `simulation_id` names the compute
    job. `files` names the forecast's outputs once the job completes; `error`
    says why a job failed. Forecasts stored before triggers have none.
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
    trigger: Trigger | None = None
    updated_at: str


class ClaimedJob(BaseModel):
    """A leased job of one run. Every later call names `job_id` and `lease_token`."""

    job_id: UUID
    kind: JobKind
    lease_token: UUID
    attempt: int
    lease_seconds: float
    model: Model
    input: EarthquakeInput


class HeartbeatResponse(BaseModel):
    """Whether an operator asked to stop the job. The worker stops when true."""

    cancel_requested: bool
    lease_seconds: float


class UploadTarget(BaseModel):
    """A presigned PUT for one output. The PUT must send `content_type`.

    When `content_encoding` is set, the worker compresses the file with it and
    sends it as the `Content-Encoding` header, so the store serves it that way.
    """

    name: str
    url: str
    content_type: str
    content_encoding: str | None = None
    expires_at: str


class UploadTargets(BaseModel):
    uploads: list[UploadTarget]
