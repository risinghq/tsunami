"""The remote worker runs jobs through the real routes, against PostgreSQL.

The worker's HTTP client reaches the API in process and the object store
through a fake that keeps each presigned PUT in the in-memory bucket.
"""

from __future__ import annotations

import asyncio
import contextlib
import threading
import time
import uuid
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import httpx2
import pytest
import pytest_asyncio
from memory_bucket import Bucket
from queue_roles import Roles
from rqueue import Admin, Queue
from test_remote_jobs_integration import (
    ADMIN,
    CALCULATION,
    TOKEN,
    TRAVEL_TIMES,
    _job,
    _queue_state,
    _submit,
)

from api import remote_job_routes, remote_worker
from api.core import broker, tasks
from api.core.settings import COMPUTE_QUEUE_SCHEMA
from api.core.storage import OutputStore
from api.main import app
from api.remote_worker import (
    ComputeApi,
    Credential,
    EnrollmentRefused,
    WorkerRevoked,
    obtain_credential,
    run_job,
    save_credential,
)
from api.schemas import ClaimedJob
from tsdhn.domain import CalculationResponse, EarthquakeInput, TsunamiTravelResponse
from tsdhn.engine import (
    OUTPUT_SPECS,
    OutputFile,
    SimulationOutputs,
    SimulationResult,
)
from tsdhn.runtime import RuntimeContext

pytestmark = pytest.mark.integration

HOST = "gpu-01.lab"
REQUIRED = [spec for spec in OUTPUT_SPECS if spec.required]


class ObjectStore:
    """Serves presigned PUTs into the bucket, or refuses them when told to."""

    def __init__(self, bucket: Bucket) -> None:
        self.bucket = bucket
        self.refuse = False
        self.content_types: dict[str, str] = {}

    def handle(self, request: httpx2.Request) -> httpx2.Response:
        if self.refuse:
            return httpx2.Response(403)
        key = request.url.path.split("/tsdhn-results/", 1)[1]
        self.bucket.objects[key] = request.content
        self.content_types[key] = request.headers["Content-Type"]
        return httpx2.Response(200)


@pytest.fixture
def object_store(bucket: Bucket) -> ObjectStore:
    return ObjectStore(bucket)


@pytest_asyncio.fixture
async def http(
    queue: Queue,
    roles: Roles,
    store: OutputStore,
    object_store: ObjectStore,
    monkeypatch: pytest.MonkeyPatch,
) -> AsyncIterator[httpx2.AsyncClient]:
    """The worker's client: the API on the test database plus the object store."""
    monkeypatch.setenv("COMPUTE_API_TOKEN", TOKEN)
    monkeypatch.setattr(remote_job_routes, "output_store", store)
    monkeypatch.setattr(remote_job_routes, "CLAIM_WAIT_SECONDS", 0.0)
    await broker.open_broker(roles.url(roles.worker))
    try:
        async with httpx2.AsyncClient(
            transport=httpx2.ASGITransport(app=app),
            mounts={"https://storage.test": httpx2.MockTransport(object_store.handle)},
            base_url="http://api/api/v1/worker",
        ) as client:
            yield client
    finally:
        await broker.close_broker()


async def _code(http: httpx2.AsyncClient) -> str:
    issued = await http.post(
        "http://api/api/v1/admin/enrollments",
        json={"institution": "UNMSM"},
        headers=ADMIN,
    )
    return str(issued.json()["code"])


async def _enrolled(http: httpx2.AsyncClient, tmp_path: Path) -> ComputeApi:
    credential = await obtain_credential(
        http, tmp_path / "credential.json", code=await _code(http), name="gpu-01"
    )
    return ComputeApi(http, credential.token)


async def _claimed(api: ComputeApi) -> ClaimedJob:
    job = await api.claim(HOST)
    assert job is not None
    return job


def _result(work_dir: Path) -> SimulationResult:
    files = []
    for spec in REQUIRED:
        path = work_dir / spec.relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f'{{"output": "{spec.name}"}}', encoding="utf-8")
        files.append(OutputFile(spec.name, path, spec.content_type))
    return SimulationResult(
        calculation=CalculationResponse.model_validate(CALCULATION),
        travel_times=TsunamiTravelResponse.model_validate(TRAVEL_TIMES),
        runtime=RuntimeContext(model_dir=work_dir, model_version="test"),
        outputs=SimulationOutputs(root=work_dir, files=tuple(files)),
    )


def _finishing(
    _data: EarthquakeInput,
    work_dir: Path,
    *,
    resume: bool,
    model: str,
    on_progress: Any,
) -> SimulationResult:
    # The kernel's last report names the outputs, which the progress route
    # does not accept, so the worker must drop it.
    on_progress(
        "Processing tsunami",
        {"step": "tsunami", "step_index": 3, "total_steps": 8, "outputs": ["input"]},
    )
    return _result(work_dir)


def _failing(_data: EarthquakeInput, _work_dir: Path, **_: Any) -> SimulationResult:
    raise ValueError("the grid has no ocean cells")


async def _until_status(simulation_id: uuid.UUID, status: str) -> None:
    while (await _job(simulation_id))["status"] != status:
        await asyncio.sleep(0.05)


@pytest.mark.asyncio
async def test_a_served_worker_enrolls_runs_a_job_and_uploads_its_outputs(
    http: httpx2.AsyncClient,
    bucket: Bucket,
    object_store: ObjectStore,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(tasks, "run_simulation", _finishing)
    simulation_id = await _submit()
    credential_file = tmp_path / "state" / "credential.json"
    jobs_dir = tmp_path / "jobs"
    heartbeat = tmp_path / "heartbeat"

    serving = asyncio.create_task(
        remote_worker.serve(
            http,
            credential_file=credential_file,
            enrollment_code=await _code(http),
            name="gpu-01",
            jobs_dir=jobs_dir,
            concurrency=1,
            heartbeat_file=heartbeat,
        )
    )
    try:
        await asyncio.wait_for(_until_status(simulation_id, "completed"), 30)
    finally:
        serving.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await serving

    assert credential_file.stat().st_mode & 0o777 == 0o600
    finished = await _job(simulation_id)
    assert finished["step"] == "tsunami"
    for spec in REQUIRED:
        key = f"simulations/{simulation_id}/outputs/{spec.filename}"
        assert bucket.objects[key] == f'{{"output": "{spec.name}"}}'.encode()
        assert object_store.content_types[key] == spec.content_type
    assert heartbeat.exists()
    assert not (jobs_dir / str(simulation_id)).exists()


@pytest.mark.asyncio
async def test_a_kernel_error_fails_the_job_for_good(
    http: httpx2.AsyncClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(tasks, "run_simulation", _failing)
    api = await _enrolled(http, tmp_path)
    simulation_id = await _submit()
    job = await _claimed(api)

    await run_job(api, job, jobs_dir=tmp_path / "jobs", heartbeat_file=None)

    assert await _queue_state(str(job.job_id)) == "failed"
    assert (await _job(simulation_id))["status"] == "failed"


@pytest.mark.asyncio
async def test_a_refused_upload_is_retried_and_keeps_the_workspace(
    http: httpx2.AsyncClient,
    object_store: ObjectStore,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(tasks, "run_simulation", _finishing)
    object_store.refuse = True
    api = await _enrolled(http, tmp_path)
    simulation_id = await _submit()
    job = await _claimed(api)

    await run_job(api, job, jobs_dir=tmp_path / "jobs", heartbeat_file=None)

    assert await _queue_state(str(job.job_id)) == "pending"
    assert (tmp_path / "jobs" / str(simulation_id)).is_dir()


@pytest.mark.asyncio
async def test_a_worker_that_lost_its_lease_stands_down_silently(
    http: httpx2.AsyncClient,
    bucket: Bucket,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(tasks, "run_simulation", _finishing)
    api = await _enrolled(http, tmp_path)
    simulation_id = await _submit()
    claimed = await _claimed(api)
    stale = claimed.model_copy(update={"lease_token": uuid.uuid4()})
    state = await _queue_state(str(claimed.job_id))
    checkpoint = tmp_path / "jobs" / str(simulation_id) / "checkpoint"
    checkpoint.parent.mkdir(parents=True)
    checkpoint.write_text("step 2", encoding="utf-8")

    await run_job(api, stale, jobs_dir=tmp_path / "jobs", heartbeat_file=None)

    assert await _queue_state(str(claimed.job_id)) == state
    assert (await _job(simulation_id))["status"] == "running"
    assert not bucket.objects
    assert checkpoint.read_text(encoding="utf-8") == "step 2"


@pytest.mark.asyncio
async def test_a_cancelled_job_stops_its_kernel(
    http: httpx2.AsyncClient,
    queue: Queue,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    stopped = threading.Event()

    def running(
        _data: EarthquakeInput, _work_dir: Path, *, on_progress: Any, **_: Any
    ) -> SimulationResult:
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            try:
                on_progress("Processing tsunami", {"step": "tsunami"})
            except tasks.AbandonedAttempt:
                stopped.set()
                raise
            time.sleep(0.02)
        raise AssertionError("the kernel was never told to stop")

    monkeypatch.setattr(tasks, "run_simulation", running)
    api = await _enrolled(http, tmp_path)
    simulation_id = await _submit()
    claimed = await _claimed(api)
    await Admin(queue.pool, schema=COMPUTE_QUEUE_SCHEMA).cancel_job(claimed.job_id)
    job = claimed.model_copy(update={"lease_seconds": 0.2})

    await asyncio.wait_for(
        run_job(api, job, jobs_dir=tmp_path / "jobs", heartbeat_file=None), 10
    )

    assert await asyncio.to_thread(stopped.wait, 10)
    assert (await _job(simulation_id))["status"] != "completed"


@pytest.mark.asyncio
async def test_a_revoked_token_stops_the_worker(
    http: httpx2.AsyncClient, tmp_path: Path
) -> None:
    credential_file = tmp_path / "credential.json"
    save_credential(
        credential_file,
        Credential(
            worker_id=str(uuid.uuid4()), name="gpu-01", institution="UNMSM", token="x"
        ),
    )

    with pytest.raises(WorkerRevoked):
        await asyncio.wait_for(
            remote_worker.serve(
                http,
                credential_file=credential_file,
                enrollment_code="",
                name="gpu-01",
                jobs_dir=tmp_path / "jobs",
                concurrency=1,
                heartbeat_file=None,
            ),
            10,
        )


@pytest.mark.asyncio
async def test_enrollment_is_refused_without_a_valid_code_and_kept_once_granted(
    http: httpx2.AsyncClient, tmp_path: Path
) -> None:
    credential_file = tmp_path / "credential.json"

    with pytest.raises(EnrollmentRefused):
        await obtain_credential(http, credential_file, code="", name="gpu-01")
    with pytest.raises(EnrollmentRefused):
        await obtain_credential(http, credential_file, code="unknown", name="gpu-01")
    assert not credential_file.exists()

    granted = await obtain_credential(
        http, credential_file, code=await _code(http), name="gpu-01"
    )
    kept = await obtain_credential(http, credential_file, code="", name="gpu-01")

    assert kept == granted
    assert granted.institution == "UNMSM"
