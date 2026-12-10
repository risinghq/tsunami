"""The remote worker runs jobs through the real routes, against PostgreSQL.

The worker reaches the API in process and the object store through the
in-memory bucket. Only the kernel is replaced. Each test reads the outcome the
way its readers do: clients through the job routes and their downloads,
operators through pgjob's `Admin`, and the host through the worker's files.
"""

from __future__ import annotations

import asyncio
import contextlib
import threading
import time
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import httpx2
import pytest
import pytest_asyncio
from conftest import UseTiming
from memory_bucket import Bucket
from pgjob import JobState
from pgjob.admin import Admin
from pydantic import BaseModel
from remote_api import (
    ADMIN,
    API,
    CALCULATION,
    TRAVEL_TIMES,
    WAITING,
    download,
    enrollment_code,
    queue_state,
    status,
    submit,
)

from api import remote_worker
from api.core import tasks
from api.core.storage import content_encoding
from api.main import app
from api.remote_worker import (
    ComputeApi,
    EnrollmentRefused,
    WorkerRevoked,
    obtain_credential,
    run_job,
)
from api.schemas import ClaimedJob
from tsdhn.domain import CalculationResponse, EarthquakeInput, TsunamiTravelResponse
from tsdhn.engine import OUTPUT_SPECS, OutputFile, SimulationOutputs, SimulationResult
from tsdhn.runtime import RuntimeContext

pytestmark = pytest.mark.integration

HOST = "gpu-01.lab"
REQUIRED = [spec for spec in OUTPUT_SPECS if spec.required]
# What a kernel leaves in its workspace to resume from.
CHECKPOINT = "checkpoint"


class Network(httpx2.AsyncBaseTransport):
    """The link from the worker to the API, which fails the requests a test plants.

    `faults` maps a route suffix to what its next request meets instead of the
    API: a transport error or an HTTP status. Each fault is met once.
    """

    def __init__(self) -> None:
        self._api = httpx2.ASGITransport(app=app)
        self.faults: dict[str, Exception | int] = {}
        self.met: list[str] = []

    async def handle_async_request(self, request: httpx2.Request) -> httpx2.Response:
        for route, fault in self.faults.items():
            if request.url.path.endswith(route):
                del self.faults[route]
                self.met.append(route)
                if isinstance(fault, Exception):
                    raise fault
                return httpx2.Response(fault)
        return await self._api.handle_async_request(request)


@pytest.fixture
def network() -> Network:
    return Network()


@pytest_asyncio.fixture
async def worker_http(
    client: httpx2.AsyncClient, bucket: Bucket, network: Network
) -> AsyncIterator[httpx2.AsyncClient]:
    """The worker's own client, based at the worker routes as deployed."""
    async with httpx2.AsyncClient(
        transport=network,
        mounts={"https://storage.test": httpx2.MockTransport(bucket.serve)},
        base_url=f"{API}/worker",
    ) as http:
        yield http


async def _enrolled(
    client: httpx2.AsyncClient, worker_http: httpx2.AsyncClient, tmp_path: Path
) -> ComputeApi:
    credential = await obtain_credential(
        worker_http,
        tmp_path / "credential.json",
        code=await enrollment_code(client),
        name="gpu-01",
    )
    return ComputeApi(worker_http, credential.token)


async def _claimed(api: ComputeApi) -> ClaimedJob:
    job = await api.claim(HOST)
    assert job is not None
    return job


async def _until_status(
    client: httpx2.AsyncClient, simulation_id: str, expected: str
) -> None:
    while (await status(client, simulation_id))["status"] != expected:
        await asyncio.sleep(0.02)


def _workspaces(jobs_dir: Path) -> list[Path]:
    if not jobs_dir.is_dir():
        return []
    return [entry for entry in jobs_dir.iterdir() if entry.is_dir()]


REPORTED: dict[str, tuple[type[BaseModel], BaseModel]] = {
    "calculation": (
        CalculationResponse,
        CalculationResponse.model_validate(CALCULATION),
    ),
    "travel_times_json": (
        TsunamiTravelResponse,
        TsunamiTravelResponse.model_validate(TRAVEL_TIMES),
    ),
}


def _content(name: str) -> bytes:
    return f'{{"output": "{name}"}}'.encode()


def _result(work_dir: Path) -> SimulationResult:
    files = []
    for spec in REQUIRED:
        path = work_dir / spec.relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(_content(spec.name))
        files.append(OutputFile(spec.name, path, spec.content_type))
    return SimulationResult(
        calculation=CalculationResponse.model_validate(CALCULATION),
        travel_times=TsunamiTravelResponse.model_validate(TRAVEL_TIMES),
        runtime=RuntimeContext(model_dir=work_dir, model_version="test"),
        outputs=SimulationOutputs(root=work_dir, files=tuple(files)),
    )


def _finishing(
    _data: EarthquakeInput, work_dir: Path, *, on_progress: Any, **_: Any
) -> SimulationResult:
    work_dir.mkdir(parents=True, exist_ok=True)
    (work_dir / CHECKPOINT).write_text("step 2", encoding="utf-8")
    # The kernel's last report names its outputs, which the progress route
    # does not take; the run must still complete.
    on_progress(
        "Processing tsunami",
        {"step": "tsunami", "step_index": 3, "total_steps": 8, "outputs": ["input"]},
    )
    return _result(work_dir)


def _failing(_data: EarthquakeInput, _work_dir: Path, **_: Any) -> SimulationResult:
    raise ValueError("the grid has no ocean cells")


def _until_stopped(stopped: threading.Event) -> Any:
    """A kernel that reports progress until the worker refuses a report."""

    def running(
        _data: EarthquakeInput, _work_dir: Path, *, on_progress: Any, **_: Any
    ) -> SimulationResult:
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            try:
                on_progress("Processing tsunami", {"step": "tsunami"})
            except Exception:
                stopped.set()
                raise
            time.sleep(0.02)
        raise AssertionError("the kernel was never told to stop")

    return running


@contextlib.asynccontextmanager
async def _serving(
    client: httpx2.AsyncClient, worker_http: httpx2.AsyncClient, tmp_path: Path
) -> AsyncIterator[None]:
    """A worker host serving jobs as the deployed process does, until the block ends."""
    serving = asyncio.create_task(
        remote_worker.serve(
            worker_http,
            credential_file=tmp_path / "state" / "credential.json",
            enrollment_code=await enrollment_code(client),
            name="gpu-01",
            jobs_dir=tmp_path / "jobs",
            concurrency=1,
            heartbeat_file=tmp_path / "heartbeat",
        )
    )
    try:
        yield
    finally:
        serving.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await serving


@pytest.mark.asyncio
async def test_a_served_worker_enrolls_runs_a_job_and_publishes_its_outputs(
    client: httpx2.AsyncClient,
    worker_http: httpx2.AsyncClient,
    use_timing: UseTiming,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(tasks, "run_simulation", _finishing)
    use_timing(**WAITING)
    simulation_id = await submit(client)

    async with _serving(client, worker_http, tmp_path):
        await asyncio.wait_for(_until_status(client, simulation_id, "completed"), 30)

    credential_file = tmp_path / "state" / "credential.json"
    assert credential_file.stat().st_mode & 0o777 == 0o600
    assert (await status(client, simulation_id))["step"] == "tsunami"
    for spec in REQUIRED:
        published = await download(client, simulation_id, spec.name)
        assert published.status_code == 200, spec.name
        if spec.storage == "result":
            # The row keeps what the worker reported, not the file it wrote.
            model, reported = REPORTED[spec.name]
            assert model.model_validate_json(published.content) == reported, spec.name
        else:
            assert published.content == _content(spec.name), spec.name
        assert published.headers["Content-Type"] == spec.content_type, spec.name
        # The job row keeps the other outputs, and the API serves them as is.
        stored_encoding = (
            content_encoding(spec.content_type) if spec.storage == "object" else None
        )
        assert published.headers.get("Content-Encoding") == stored_encoding, spec.name
    assert (tmp_path / "heartbeat").exists()
    assert _workspaces(tmp_path / "jobs") == []


@pytest.mark.asyncio
async def test_a_worker_rides_out_an_unreachable_or_failing_api(
    client: httpx2.AsyncClient,
    worker_http: httpx2.AsyncClient,
    network: Network,
    use_timing: UseTiming,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A failed claim is retried, and a lost heartbeat or report leaves the run going."""

    def through_the_outage(
        data: EarthquakeInput, work_dir: Path, *, on_progress: Any, **rest: Any
    ) -> SimulationResult:
        on_progress("Processing tsunami", {"step": "tsunami"})
        deadline = time.monotonic() + 10
        while "/heartbeat" in network.faults and time.monotonic() < deadline:
            time.sleep(0.01)
        return _finishing(data, work_dir, on_progress=on_progress, **rest)

    monkeypatch.setattr(tasks, "run_simulation", through_the_outage)
    monkeypatch.setattr(remote_worker, "RETRY_FIRST_SECONDS", 0.01)
    # A short lease makes the worker heartbeat while the kernel runs.
    use_timing(**WAITING, lease_seconds=0.4)
    network.faults.update(
        {
            "/jobs/claim": httpx2.ConnectError("connection refused"),
            "/progress": httpx2.ReadTimeout("no answer"),
            "/heartbeat": 503,
        }
    )
    simulation_id = await submit(client)

    async with _serving(client, worker_http, tmp_path):
        await asyncio.wait_for(_until_status(client, simulation_id, "completed"), 30)

    assert sorted(network.met) == ["/heartbeat", "/jobs/claim", "/progress"]
    published = await download(client, simulation_id, REQUIRED[0].name)
    assert published.content == _content(REQUIRED[0].name)


@pytest.mark.asyncio
async def test_a_kernel_error_fails_the_job_for_good(
    client: httpx2.AsyncClient,
    worker_http: httpx2.AsyncClient,
    admin: Admin,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(tasks, "run_simulation", _failing)
    api = await _enrolled(client, worker_http, tmp_path)
    simulation_id = await submit(client)
    job = await _claimed(api)

    await run_job(api, job, jobs_dir=tmp_path / "jobs", heartbeat_file=None)

    assert await queue_state(admin, job.job_id) == JobState.FAILED
    assert (await status(client, simulation_id))["status"] == "failed"


@pytest.mark.asyncio
async def test_a_failure_the_api_never_records_is_retried_after_its_lease_lapses(
    client: httpx2.AsyncClient,
    worker_http: httpx2.AsyncClient,
    network: Network,
    use_timing: UseTiming,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(tasks, "run_simulation", _failing)
    first = await _enrolled(client, worker_http, tmp_path / "first")
    second = await _enrolled(client, worker_http, tmp_path / "second")
    simulation_id = await submit(client)
    use_timing(lease_seconds=0.1)
    job = await _claimed(first)
    network.faults["/fail"] = 503

    await run_job(first, job, jobs_dir=tmp_path / "jobs", heartbeat_file=None)

    use_timing(**WAITING)
    retried = await _claimed(second)
    assert (retried.job_id, retried.attempt) == (job.job_id, 2)
    assert (await status(client, simulation_id))["status"] != "failed"


@pytest.mark.asyncio
async def test_a_worker_revoked_mid_job_stops_its_kernel_and_its_service(
    client: httpx2.AsyncClient,
    worker_http: httpx2.AsyncClient,
    use_timing: UseTiming,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    stopped = threading.Event()
    monkeypatch.setattr(tasks, "run_simulation", _until_stopped(stopped))
    granted = await obtain_credential(
        worker_http,
        tmp_path / "credential.json",
        code=await enrollment_code(client),
        name="gpu-01",
    )
    api = ComputeApi(worker_http, granted.token)
    await submit(client)
    use_timing(lease_seconds=0.4)
    job = await _claimed(api)
    running = asyncio.create_task(
        run_job(api, job, jobs_dir=tmp_path / "jobs", heartbeat_file=None)
    )

    revoked = await client.post(
        f"{API}/admin/remote-workers/{granted.worker_id}/revoke", headers=ADMIN
    )
    assert revoked.is_success

    with pytest.raises(WorkerRevoked):
        await asyncio.wait_for(running, 10)
    assert await asyncio.to_thread(stopped.wait, 10)


@pytest.mark.asyncio
async def test_a_refused_upload_is_retried_and_keeps_the_workspace(
    client: httpx2.AsyncClient,
    worker_http: httpx2.AsyncClient,
    bucket: Bucket,
    admin: Admin,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(tasks, "run_simulation", _finishing)
    bucket.refuse_puts = True
    api = await _enrolled(client, worker_http, tmp_path)
    simulation_id = await submit(client)
    job = await _claimed(api)

    await run_job(api, job, jobs_dir=tmp_path / "jobs", heartbeat_file=None)

    assert await queue_state(admin, job.job_id) == JobState.PENDING
    assert (await status(client, simulation_id))["status"] != "failed"
    kept = _workspaces(tmp_path / "jobs")
    assert [(w / CHECKPOINT).read_text() for w in kept] == ["step 2"]


@pytest.mark.asyncio
async def test_a_worker_whose_job_was_taken_over_stands_down_silently(
    client: httpx2.AsyncClient,
    worker_http: httpx2.AsyncClient,
    bucket: Bucket,
    admin: Admin,
    use_timing: UseTiming,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The late worker neither reports nor publishes, and keeps its workspace."""
    monkeypatch.setattr(tasks, "run_simulation", _finishing)
    late = await _enrolled(client, worker_http, tmp_path / "late")
    other = await _enrolled(client, worker_http, tmp_path / "other")
    simulation_id = await submit(client)
    use_timing(lease_seconds=0.1)
    lapsed = await _claimed(late)
    use_timing(**WAITING)
    taken = await _claimed(other)
    assert taken.attempt == 2

    jobs_dir = tmp_path / "late" / "jobs"
    await asyncio.wait_for(
        run_job(late, lapsed, jobs_dir=jobs_dir, heartbeat_file=None), 10
    )

    assert await queue_state(admin, taken.job_id) == JobState.LEASED
    assert (await status(client, simulation_id))["status"] == "running"
    assert not bucket.objects
    assert [(w / CHECKPOINT).read_text() for w in _workspaces(jobs_dir)] == ["step 2"]


@pytest.mark.asyncio
async def test_a_cancelled_job_stops_its_kernel(
    client: httpx2.AsyncClient,
    worker_http: httpx2.AsyncClient,
    admin: Admin,
    use_timing: UseTiming,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    stopped = threading.Event()
    monkeypatch.setattr(tasks, "run_simulation", _until_stopped(stopped))
    api = await _enrolled(client, worker_http, tmp_path)
    simulation_id = await submit(client)
    # A short lease makes the worker heartbeat, and so see the cancel, soon.
    use_timing(lease_seconds=0.4)
    job = await _claimed(api)
    await admin.cancel_job(job.job_id)

    await asyncio.wait_for(
        run_job(api, job, jobs_dir=tmp_path / "jobs", heartbeat_file=None), 10
    )

    assert await asyncio.to_thread(stopped.wait, 10)
    assert (await status(client, simulation_id))["status"] != "completed"


@pytest.mark.asyncio
async def test_a_revoked_worker_stops_serving(
    client: httpx2.AsyncClient, worker_http: httpx2.AsyncClient, tmp_path: Path
) -> None:
    credential_file = tmp_path / "credential.json"
    granted = await obtain_credential(
        worker_http,
        credential_file,
        code=await enrollment_code(client),
        name="gpu-01",
    )
    revoked = await client.post(
        f"{API}/admin/remote-workers/{granted.worker_id}/revoke", headers=ADMIN
    )
    assert revoked.is_success

    with pytest.raises(WorkerRevoked):
        await asyncio.wait_for(
            remote_worker.serve(
                worker_http,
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
@pytest.mark.parametrize(
    "code",
    [pytest.param("", id="no-code"), pytest.param("unknown", id="unknown-code")],
)
async def test_enrollment_without_a_valid_code_is_refused(
    worker_http: httpx2.AsyncClient, tmp_path: Path, code: str
) -> None:
    credential_file = tmp_path / "credential.json"

    with pytest.raises(EnrollmentRefused):
        await obtain_credential(worker_http, credential_file, code=code, name="gpu-01")
    assert not credential_file.exists()


@pytest.mark.asyncio
async def test_a_granted_credential_is_kept_across_starts(
    client: httpx2.AsyncClient, worker_http: httpx2.AsyncClient, tmp_path: Path
) -> None:
    credential_file = tmp_path / "credential.json"
    granted = await obtain_credential(
        worker_http,
        credential_file,
        code=await enrollment_code(client),
        name="gpu-01",
    )

    kept = await obtain_credential(worker_http, credential_file, code="", name="gpu-01")

    assert kept == granted
    assert granted.institution == "UNMSM"
