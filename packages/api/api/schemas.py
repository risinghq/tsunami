from typing import Annotated, Any, Literal, Self
from uuid import UUID

from pydantic import BaseModel, Field, StringConstraints, model_validator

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
    "ClaimRequest",
    "ClaimedJob",
    "CompletionReport",
    "EnrollmentIssued",
    "EnrollmentRequest",
    "FailureRecorded",
    "FailureReport",
    "ForecastList",
    "ForecastSummary",
    "HealthStatus",
    "HeartbeatResponse",
    "JobCreated",
    "JobDetail",
    "JobList",
    "JobQuery",
    "JobRequest",
    "JobStatusResponse",
    "LeaseHeld",
    "OpenEnrollment",
    "OutputList",
    "ProgressReport",
    "QuakeList",
    "QuakeSummary",
    "RemoteWorker",
    "RemoteWorkerList",
    "StoredOutput",
    "UploadRequest",
    "UploadTarget",
    "UploadTargets",
    "VersionInfo",
    "WorkerCredential",
    "WorkerEnrollRequest",
    "WorkerIdentity",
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


class JobDetail(JobStatusResponse):
    """One job with its small JSON outputs, by output name."""

    documents: dict[str, Any] = {}


class JobQuery(BaseModel):
    simulation_ids: list[UUID]


class JobList(BaseModel):
    """The jobs a query found. An id with no job is absent."""

    jobs: list[JobStatusResponse]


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


class QuakeDetail(QuakeSummary):
    """One quake with its map's small JSON files, by file name: each grid's
    header, each set of stations as GeoJSON and the tide-map spec. Object
    storage keeps only the grids."""

    documents: dict[str, Any] = {}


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


class ForecastDetail(ForecastSummary):
    """One forecast with its job's small JSON outputs, by output name."""

    documents: dict[str, Any] = {}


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
    staleness pgjob's readiness check uses.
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


Label = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)
]


class EnrollmentRequest(BaseModel):
    institution: Label


class EnrollmentIssued(BaseModel):
    """A one-time code. The API keeps only its digest, so it is shown once."""

    code: str
    institution: str
    expires_at: str


class OpenEnrollment(BaseModel):
    """A code that is not used yet and has not expired."""

    id: str
    institution: str
    created_at: str
    expires_at: str


class RemoteWorker(BaseModel):
    """A worker that joined with an enrollment code. `revoked_at` ends its token."""

    worker_id: str
    name: str
    institution: str
    created_at: str
    revoked_at: str | None = None
    last_seen_at: str | None = None
    last_host: str | None = None
    last_image_digest: str | None = None


class RemoteWorkerList(BaseModel):
    workers: list[RemoteWorker]
    open_enrollments: list[OpenEnrollment]


class WorkerEnrollRequest(BaseModel):
    code: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]
    name: Label


class WorkerIdentity(BaseModel):
    worker_id: str
    name: str
    institution: str


class WorkerCredential(WorkerIdentity):
    """The worker's token. The API keeps only its digest, so it is shown once."""

    token: str


# A remote worker's error type reaches compute.jobs.error, which users read, so
# it must look like an exception class name and nothing else.
ErrorType = Annotated[str, StringConstraints(pattern=r"^[A-Za-z_][A-Za-z0-9_.]{0,99}$")]
OutputName = Annotated[str, StringConstraints(max_length=64)]
ShortText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]


class ClaimRequest(BaseModel):
    """Where the worker runs. The admin page shows both."""

    host: ShortText | None = None
    image_digest: ShortText | None = None


class ClaimedJob(BaseModel):
    """A leased simulation. Every later call names `job_id` and `lease_token`."""

    job_id: UUID
    lease_token: UUID
    attempt: int
    lease_seconds: float
    compute_job_id: UUID
    simulation_id: UUID
    model: Model
    input: EarthquakeInput


class LeaseHeld(BaseModel):
    lease_token: UUID


class HeartbeatResponse(BaseModel):
    """Whether an operator asked to stop the job. The worker stops when true."""

    cancel_requested: bool
    lease_seconds: float


class ProgressReport(LeaseHeld):
    message: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)
    ]
    step: Annotated[str, StringConstraints(max_length=64)] | None = None
    step_index: Annotated[int, Field(ge=1, le=100)] | None = None
    total_steps: Annotated[int, Field(ge=1, le=100)] | None = None
    calculation: CalculationResponse | None = None
    travel_times: TsunamiTravelResponse | None = None


class UploadRequest(LeaseHeld):
    outputs: Annotated[list[OutputName], Field(min_length=1, max_length=32)]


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


class CompletionReport(LeaseHeld):
    """The finished run.

    Every named `object` output must be uploaded already. `documents` holds
    the parsed `document` outputs, which the job row keeps instead.
    """

    calculation: CalculationResponse
    travel_times: TsunamiTravelResponse
    outputs: Annotated[list[OutputName], Field(min_length=1, max_length=32)]
    documents: dict[OutputName, Any] = {}


class FailureReport(LeaseHeld):
    """A failed run. `message` stays in the queue's history, not on the job."""

    error_type: ErrorType
    message: Annotated[str, StringConstraints(max_length=2000)] = ""
    transient: bool = False


class FailureRecorded(BaseModel):
    will_retry: bool
