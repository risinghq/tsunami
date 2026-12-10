"""The API as remote worker tests see it: its public routes and pgjob's Admin.

Tests submit simulations and read their outcome the way clients and operators
do, so they hold whatever the routes and the queue store underneath.
"""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx2
from pgjob import JobState
from pgjob.admin import Admin

from api.remote_job_routes import Timing
from tsdhn.domain import EarthquakeInput
from tsdhn.engine import OUTPUT_SPECS

API = "http://api/api/v1"
TOKEN = "test-compute-api-token"
ADMIN = {"Authorization": f"Bearer {TOKEN}"}
ORIGIN = datetime(2026, 1, 23, tzinfo=UTC)
INPUT = EarthquakeInput(Mw=8.0, h=10.0, lat0=-20.5, lon0=-70.5, origin=ORIGIN)
STORAGE = {spec.name: spec.storage for spec in OUTPUT_SPECS}
REQUIRED = [spec.name for spec in OUTPUT_SPECS if spec.required]
OPTIONAL = next(
    spec.name for spec in OUTPUT_SPECS if not spec.required and spec.storage == "object"
)
CALCULATION = {
    "length": 1.0,
    "width": 2.0,
    "dislocation": 3.0,
    "seismic_moment": 4.0,
    "tsunami_warning": "none",
    "distance_to_coast": 5.0,
    "azimuth": 6.0,
    "dip": 7.0,
    "epicenter_location": "0.00/0.00",
    "rectangle_parameters": {},
    "rectangle_corners": [],
}
TRAVEL_TIMES = {
    "arrival_times": {"PORT": (ORIGIN + timedelta(hours=1)).isoformat()},
    "distances": {"PORT": 100.0},
}
RESULT = {"calculation": CALCULATION, "travel_times": TRAVEL_TIMES}


def objects(names: list[str]) -> list[str]:
    """The outputs a worker uploads; the job row keeps the rest."""
    return [name for name in names if STORAGE[name] == "object"]


def completion(names: list[str]) -> dict[str, Any]:
    """A `complete` body naming `names`, each document holding its own name."""
    documents = {
        name: {"output": name} for name in names if STORAGE[name] == "document"
    }
    return {"outputs": names, **RESULT, "documents": documents}


# A claim answers at once and a transient failure is due again at once.
IMMEDIATE = Timing(claim_wait_seconds=0.0, retry_backoff=lambda _attempt: 0.0)
# A claim that waits long enough for any state a test sets up.
WAITING = {"claim_wait_seconds": 10.0, "claim_poll_seconds": 0.01}


async def enrollment_code(client: httpx2.AsyncClient) -> str:
    issued = await client.post(
        f"{API}/admin/enrollments", json={"institution": "UNMSM"}, headers=ADMIN
    )
    assert issued.status_code == 201
    return str(issued.json()["code"])


async def enroll(client: httpx2.AsyncClient, name: str = "gpu-01") -> str:
    """Enroll a worker and return its token."""
    enrolled = await client.post(
        f"{API}/worker/enroll",
        json={"code": await enrollment_code(client), "name": name},
    )
    assert enrolled.status_code == 201
    return str(enrolled.json()["token"])


async def submit(client: httpx2.AsyncClient) -> str:
    """Submit a simulation as a client does and return its id."""
    simulation_id = str(uuid.uuid4())
    created = await client.post(
        f"{API}/jobs",
        json={
            "simulation_id": simulation_id,
            "input": INPUT.model_dump(mode="json"),
            "model": "legacy",
        },
        headers=ADMIN,
    )
    assert created.status_code == 201
    return simulation_id


async def status(client: httpx2.AsyncClient, simulation_id: str) -> dict[str, Any]:
    """The job as a client sees it."""
    response = await client.get(f"{API}/jobs/{simulation_id}", headers=ADMIN)
    assert response.status_code == 200
    body: dict[str, Any] = response.json()
    return body


async def download(
    client: httpx2.AsyncClient, simulation_id: str, name: str
) -> httpx2.Response:
    """Fetch one output the way a client does, through the presigned redirect."""
    return await client.get(
        f"{API}/jobs/{simulation_id}/outputs/{name}",
        headers=ADMIN,
        follow_redirects=True,
    )


async def queue_state(admin: Admin, job_id: uuid.UUID | str) -> JobState:
    job = await admin.get_job(uuid.UUID(str(job_id)))
    assert job is not None
    return JobState(job.state)
