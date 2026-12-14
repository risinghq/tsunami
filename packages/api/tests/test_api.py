import asyncio
import json
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from api import __version__, routes
from api import main as main_module
from api.core import db, repository
from api.core.errors import OutputsExpiredError
from api.core.storage import output_store
from api.main import app

routes_module: Any = routes

TOKEN = "test-compute-api-token"
SAMPLE = {
    "Mw": 8.0,
    "h": 10.0,
    "lat0": -20.5,
    "lon0": -70.5,
    "origin": "2026-01-23T00:00:00Z",
}
SIMULATION_ID = "4cfe522f-7e7d-46e0-96ca-7b98743fb9f5"


@pytest.fixture(autouse=True)
def _service_token(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("COMPUTE_API_TOKEN", TOKEN)
    monkeypatch.setenv("TSDHN_MODEL_DIR", str(Path("model").resolve()))


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    # These tests stub the repository, so the lifespan's pool never reaches
    # PostgreSQL.
    monkeypatch.setattr(main_module, "COMPUTE_PRODUCER_PASSWORD", "test-password")

    async def open_pool(**_kwargs: Any) -> object:
        return object()

    async def close_pool() -> None:
        return None

    monkeypatch.setattr(db, "open_pool", open_pool)
    monkeypatch.setattr(db, "close_pool", close_pool)
    with TestClient(app) as test_client:
        yield test_client


def _auth() -> dict[str, str]:
    return {"Authorization": f"Bearer {TOKEN}"}


def _async(value: Any) -> Callable[..., Any]:
    """Return an async stub yielding `value`, for the now-async repository."""

    async def stub(*_args: Any, **_kwargs: Any) -> Any:
        return value

    return stub


def test_health_is_unauthenticated(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    _stub_queue_age(monkeypatch, 0.0)
    monkeypatch.setattr(repository, "is_database_connected", _async(True))
    monkeypatch.setattr(output_store, "is_connected", lambda: True)

    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json()["status"] == "healthy"
    assert set(response.json()) == {
        "status",
        "timestamp",
        "database_connected",
        "storage_connected",
        "oldest_queued_age_seconds",
    }


def _stub_queue_age(monkeypatch: pytest.MonkeyPatch, age: float | Exception) -> None:
    async def oldest_queued_age_seconds(**_kwargs: Any) -> float:
        if isinstance(age, Exception):
            raise age
        return age

    monkeypatch.setattr(
        routes_module, "get_queue", lambda: SimpleNamespace(schema="q", name="n")
    )
    monkeypatch.setattr(
        repository, "oldest_queued_age_seconds", oldest_queued_age_seconds
    )


def test_health_reports_the_age_of_the_oldest_queued_job_and_stays_healthy(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    _stub_queue_age(monkeypatch, 5400.5)
    monkeypatch.setattr(repository, "is_database_connected", _async(True))
    monkeypatch.setattr(output_store, "is_connected", lambda: True)

    response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json()["status"] == "healthy"
    assert response.json()["oldest_queued_age_seconds"] == 5400.5


def test_health_reports_no_age_when_the_database_does_not_answer(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    _stub_queue_age(monkeypatch, 1.0)
    monkeypatch.setattr(repository, "is_database_connected", _async(False))
    monkeypatch.setattr(output_store, "is_connected", lambda: True)

    response = client.get("/api/v1/health")

    assert response.status_code == 503
    assert response.json()["oldest_queued_age_seconds"] is None


def test_health_survives_a_failed_queue_age_read(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    _stub_queue_age(monkeypatch, RuntimeError("no queue table"))
    monkeypatch.setattr(repository, "is_database_connected", _async(True))
    monkeypatch.setattr(output_store, "is_connected", lambda: True)

    response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json()["oldest_queued_age_seconds"] is None


@pytest.mark.parametrize(
    ("database_up", "storage_up"), [(True, False), (False, True), (False, False)]
)
def test_health_answers_503_when_a_dependency_is_down(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    database_up: bool,
    storage_up: bool,
) -> None:
    _stub_queue_age(monkeypatch, 0.0)
    monkeypatch.setattr(repository, "is_database_connected", _async(database_up))
    monkeypatch.setattr(output_store, "is_connected", lambda: storage_up)

    response = client.get("/api/v1/health")

    assert response.status_code == 503
    assert response.json()["status"] == "degraded"
    assert response.json()["database_connected"] is database_up
    assert response.json()["storage_connected"] is storage_up


def test_version(client: TestClient) -> None:
    response = client.get("/api/v1/version")
    assert response.status_code == 200
    assert response.json() == {"name": "tsdhn-api", "version": __version__}


def test_get_job_returns_its_status_and_documents(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        repository,
        "get_job_status",
        _async(
            {
                "status": "running",
                "details": "Processing tsunami",
                "step": "tsunami",
                "step_index": 3,
                "total_steps": 8,
                "outputs": [],
            }
        ),
    )
    documents: dict[str, object] = {"station_records": {"stations": []}}
    monkeypatch.setattr(repository, "get_documents", _async(documents))

    response = client.get(f"/api/v1/jobs/{SIMULATION_ID}", headers=_auth())

    assert response.status_code == 200
    assert response.json()["simulation_id"] == SIMULATION_ID
    assert response.json()["status"] == "running"
    assert response.json()["step_index"] == 3
    assert response.json()["documents"] == documents


def test_get_job_maps_unknown_job_to_not_found(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def unknown(_simulation_id: str) -> dict[str, Any]:
        raise ValueError("unknown")

    monkeypatch.setattr(
        repository,
        "get_job_status",
        unknown,
    )

    response = client.get(f"/api/v1/jobs/{SIMULATION_ID}", headers=_auth())

    assert response.status_code == 404


def test_a_job_query_needs_the_token_and_returns_the_jobs_it_found(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    found = {"simulation_id": SIMULATION_ID, "status": "completed", "outputs": ["map"]}
    monkeypatch.setattr(repository, "list_job_statuses", _async([found]))
    query = {"simulation_ids": [SIMULATION_ID, "f3b5e5f6-6a43-4c3c-9d0e-0a1b2c3d4e5f"]}

    assert client.post("/api/v1/jobs/query", json=query).status_code == 401
    response = client.post("/api/v1/jobs/query", headers=_auth(), json=query)

    assert response.status_code == 200
    [job] = response.json()["jobs"]
    assert found.items() <= job.items()


def test_calculations_rejects_missing_token(client: TestClient) -> None:
    response = client.post("/api/v1/calculations", json=SAMPLE)
    assert response.status_code == 401


def test_calculations_returns_preview(client: TestClient) -> None:
    response = client.post("/api/v1/calculations", headers=_auth(), json=SAMPLE)
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"calculation", "travel_times"}
    assert body["calculation"]["length"] > 0
    assert body["calculation"]["width"] > 0
    assert body["travel_times"]["arrival_times"]


def test_jobs_rejects_missing_token(client: TestClient) -> None:
    response = client.post(
        "/api/v1/jobs",
        json={"simulation_id": SIMULATION_ID, "input": SAMPLE},
    )
    assert response.status_code == 401


def test_jobs_use_simulation_id_to_reuse_an_existing_job(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[dict[str, Any]] = []

    async def create_or_get_job(**kwargs: Any) -> dict[str, Any]:
        calls.append(kwargs)
        return {
            "status": "queued",
        }

    monkeypatch.setattr(repository, "create_or_get_job", create_or_get_job)

    response = client.post(
        "/api/v1/jobs",
        headers=_auth(),
        json={"simulation_id": SIMULATION_ID, "input": SAMPLE, "model": "legacy"},
    )

    assert response.status_code == 201
    assert response.json() == {
        "simulation_id": SIMULATION_ID,
        "status": "queued",
    }
    assert calls[0]["simulation_id"] == SIMULATION_ID
    # The route hands the repository the queue seam, not a queue import.
    assert calls[0]["defer"] is routes_module.enqueue_simulation


@pytest.mark.parametrize(
    ("model", "code"),
    [("forecast", 201), ("legacy", 201), ("gmt", 422), (None, 422)],
)
def test_jobs_take_a_known_model(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, model: str | None, code: int
) -> None:
    calls: list[dict[str, Any]] = []

    async def create_or_get_job(**kwargs: Any) -> dict[str, Any]:
        calls.append(kwargs)
        return {"status": "queued"}

    monkeypatch.setattr(repository, "create_or_get_job", create_or_get_job)

    response = client.post(
        "/api/v1/jobs",
        headers=_auth(),
        json={"simulation_id": SIMULATION_ID, "input": SAMPLE}
        | ({} if model is None else {"model": model}),
    )

    assert response.status_code == code
    assert [call["model"] for call in calls] == ([model] if code == 201 else [])


def test_outputs_require_a_token(client: TestClient) -> None:
    assert client.get(f"/api/v1/jobs/{SIMULATION_ID}/outputs").status_code == 401


def test_outputs_list_is_empty_until_the_job_completes(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(repository, "get_outputs", _async([]))

    response = client.get(f"/api/v1/jobs/{SIMULATION_ID}/outputs", headers=_auth())
    assert response.status_code == 200
    assert response.json() == {"simulation_id": SIMULATION_ID, "outputs": []}


def test_outputs_list_names_what_the_job_produced(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        repository,
        "get_outputs",
        _async(
            [
                {
                    "name": "max_height_map",
                    "key": f"simulations/{SIMULATION_ID}/outputs/maxola.pdf",
                    "filename": "maxola.pdf",
                    "content_type": "application/pdf",
                }
            ]
        ),
    )

    response = client.get(f"/api/v1/jobs/{SIMULATION_ID}/outputs", headers=_auth())
    assert response.status_code == 200
    assert response.json()["outputs"] == [
        {
            "name": "max_height_map",
            "filename": "maxola.pdf",
            "content_type": "application/pdf",
        }
    ]
    # Storage object keys must not reach the client.
    assert "key" not in response.text


def test_output_download_redirects_to_a_presigned_url(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        repository,
        "get_outputs",
        _async(
            [
                {
                    "name": "max_height_map",
                    "key": f"simulations/{SIMULATION_ID}/outputs/maxola.pdf",
                    "filename": "maxola.pdf",
                    "content_type": "application/pdf",
                }
            ]
        ),
    )
    monkeypatch.setattr(
        output_store,
        "presigned_url",
        lambda key, *, filename, cache_control=None: (
            f"https://storage.example/{key}?cache={str(cache_control).replace(' ', '')}"
        ),
    )

    response = client.get(
        f"/api/v1/jobs/{SIMULATION_ID}/outputs/max_height_map",
        headers=_auth(),
        follow_redirects=False,
    )
    assert response.status_code == 307
    assert response.headers["location"] == (
        f"https://storage.example/simulations/{SIMULATION_ID}/outputs/maxola.pdf"
        "?cache=private,max-age=3600,immutable"
    )
    assert response.headers["cache-control"] == "private, max-age=900"


def test_a_document_output_is_served_from_the_job_row(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        repository,
        "get_outputs",
        _async(
            [
                {
                    "name": "tides",
                    "filename": "tides.json",
                    "content_type": "application/json",
                }
            ]
        ),
    )
    asked: list[tuple[str, str]] = []

    async def document(simulation_id: str, name: str) -> str:
        asked.append((simulation_id, name))
        return '{"stations": []}'

    monkeypatch.setattr(repository, "get_document", document)

    response = client.get(
        f"/api/v1/jobs/{SIMULATION_ID}/outputs/tides",
        headers=_auth(),
        follow_redirects=False,
    )

    assert response.status_code == 200
    assert response.json() == {"stations": []}
    assert asked == [(SIMULATION_ID, "tides")]
    assert response.headers["content-disposition"] == (
        'attachment; filename="tides.json"'
    )
    assert response.headers["cache-control"] == "private, max-age=3600, immutable"


def test_unknown_output_name_is_404(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(repository, "get_outputs", _async([]))

    response = client.get(
        f"/api/v1/jobs/{SIMULATION_ID}/outputs/nope",
        headers=_auth(),
        follow_redirects=False,
    )
    assert response.status_code == 404


@pytest.mark.parametrize("suffix", ["outputs", "outputs/max_height_map"])
def test_expired_outputs_are_gone(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, suffix: str
) -> None:
    async def expired(_simulation_id: str) -> list[dict[str, str]]:
        raise OutputsExpiredError(datetime(2026, 10, 1, 8, 30, tzinfo=UTC))

    monkeypatch.setattr(repository, "get_outputs", expired)

    response = client.get(
        f"/api/v1/jobs/{SIMULATION_ID}/{suffix}",
        headers=_auth(),
        follow_redirects=False,
    )

    assert response.status_code == 410
    assert response.json()["detail"] == "Output files expired on 2026-10-01"


def test_output_download_maps_an_unknown_job_to_not_found(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def unknown(_simulation_id: str) -> list[dict[str, str]]:
        raise ValueError("unknown")

    monkeypatch.setattr(repository, "get_outputs", unknown)

    response = client.get(
        f"/api/v1/jobs/{SIMULATION_ID}/outputs/max_height_map",
        headers=_auth(),
        follow_redirects=False,
    )

    assert response.status_code == 404


QUAKE = {
    "number": 20260847,
    "origin": "2026-12-05T21:55:35Z",
    "lon": -75.77,
    "lat": -7.98,
    "depth": 15000.0,
    "magnitude": 4.6,
    "regime": "crustal",
    "stations": 8,
    "records": 1,
    "largest_intensity": 3.1,
    "largest_pga": 0.12,
    "files": ["map.json", "mmi.u16"],
    "mapped_at": "2026-12-05T22:10:00Z",
}


def test_the_admin_overview_requires_a_token(client: TestClient) -> None:
    assert client.get("/api/v1/admin/overview").status_code == 401


def test_the_admin_overview_reads_this_deployments_queue(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked: dict[str, str] = {}

    async def admin_overview(*, queue_schema: str, queue_name: str) -> Any:
        asked.update(schema=queue_schema, name=queue_name)
        return {
            "workers": [],
            "queue": {
                "queued": 2,
                "running": 0,
                "completed_last_day": 0,
                "failed_last_day": 0,
                "oldest_queued_age_seconds": 12.0,
            },
            "recent_jobs": [],
        }

    monkeypatch.setattr(repository, "admin_overview", admin_overview)
    monkeypatch.setattr(
        routes_module,
        "get_queue",
        lambda: SimpleNamespace(schema="task_queue", name="tsdhn"),
    )

    response = client.get("/api/v1/admin/overview", headers=_auth())

    assert response.status_code == 200
    assert response.json()["queue"]["queued"] == 2
    assert asked == {"schema": "task_queue", "name": "tsdhn"}


def test_quakes_require_a_token(client: TestClient) -> None:
    assert client.get("/api/v1/quakes").status_code == 401


class _Rows:
    """`compute.quakes` and `compute.forecasts`, behind the repository calls."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.quakes: dict[int, tuple[dict[str, Any], dict[str, Any]]] = {}
        self.forecasts: dict[str, dict[str, Any]] = {}
        for name in ("list_quakes", "get_quake", "put_quake"):
            monkeypatch.setattr(repository, name, getattr(self, name))
        for name in ("list_forecasts", "get_forecast", "put_forecast"):
            monkeypatch.setattr(repository, name, getattr(self, name))

    async def list_quakes(self) -> list[dict[str, Any]]:
        return [summary for summary, _ in self.quakes.values()]

    async def get_quake(
        self, number: int
    ) -> tuple[dict[str, Any], dict[str, Any]] | None:
        return self.quakes.get(number)

    async def put_quake(
        self, number: int, summary: dict[str, Any], documents: dict[str, Any]
    ) -> None:
        self.quakes[number] = (summary, documents)

    async def list_forecasts(self) -> list[dict[str, Any]]:
        return list(self.forecasts.values())

    async def get_forecast(self, event: str) -> dict[str, Any] | None:
        return self.forecasts.get(event)

    async def put_forecast(self, summary: dict[str, Any]) -> None:
        self.forecasts[summary["event"]] = summary


@pytest.fixture
def rows(monkeypatch: pytest.MonkeyPatch) -> _Rows:
    return _Rows(monkeypatch)


MAP_SPEC = {"layers": ["mmi"]}


def test_a_published_quake_is_listed_and_served_with_its_documents(
    client: TestClient, rows: _Rows
) -> None:
    put = client.put(
        "/api/v1/quakes/20260847",
        headers=_auth(),
        json=QUAKE | {"documents": {"map.json": MAP_SPEC}},
    )

    listed = client.get("/api/v1/quakes", headers=_auth())
    one = client.get("/api/v1/quakes/20260847", headers=_auth())
    spec = client.get("/api/v1/quakes/20260847/files/map.json", headers=_auth())
    missing = client.get("/api/v1/quakes/1", headers=_auth())

    assert put.status_code == 204
    assert listed.json()["quakes"][0]["number"] == 20260847
    assert "documents" not in listed.json()["quakes"][0]
    assert one.json()["files"] == ["map.json", "mmi.u16"]
    assert one.json()["documents"] == {"map.json": MAP_SPEC}
    assert spec.json() == MAP_SPEC
    # A remap replaces the row under the same address.
    assert spec.headers["cache-control"] == "no-cache"
    assert missing.status_code == 404


def test_a_quake_is_refused_under_another_events_number(
    client: TestClient, rows: _Rows
) -> None:
    response = client.put("/api/v1/quakes/1", headers=_auth(), json=QUAKE)

    assert response.status_code == 422
    assert rows.quakes == {}


def test_quake_file_redirects_only_for_a_listed_file(
    client: TestClient, rows: _Rows, monkeypatch: pytest.MonkeyPatch
) -> None:
    rows.quakes[20260847] = (QUAKE, {})
    monkeypatch.setattr(
        output_store,
        "presigned_url",
        lambda key, *, filename, cache_control=None: (
            f"https://storage.example/{key}?name={filename}&cache={cache_control}"
        ),
    )

    found = client.get(
        "/api/v1/quakes/20260847/files/mmi.u16",
        headers=_auth(),
        follow_redirects=False,
    )
    unlisted = client.get(
        "/api/v1/quakes/20260847/files/secret.txt",
        headers=_auth(),
        follow_redirects=False,
    )

    assert found.status_code == 307
    assert found.headers["location"] == (
        "https://storage.example/quakes/20260847/mmi.u16"
        "?name=20260847-mmi.u16&cache=None"
    )
    assert unlisted.status_code == 404


FORECAST = {
    "event": "us6000uee5",
    "origin": "2026-12-05T08:12:44Z",
    "lon": 177.1494,
    "lat": 51.7693,
    "depth": 10.0,
    "magnitude": 7.4,
    "magnitude_type": "mww",
    "place": "295 km ESE of Attu Station, Alaska",
    "fault": "usgs",
    "mechanism": {"strike": 233.13, "dip": 67.93, "rake": -17.12},
    "simulation_id": SIMULATION_ID,
    "status": "completed",
    "files": ["max_height_grid", "tides"],
    "updated_at": "2026-12-05T09:00:00Z",
}


def test_forecasts_require_a_token(client: TestClient) -> None:
    assert client.get("/api/v1/forecasts").status_code == 401


def test_a_published_forecast_is_listed_with_its_jobs_documents(
    client: TestClient, rows: _Rows, monkeypatch: pytest.MonkeyPatch
) -> None:
    documents: dict[str, object] = {"tides": {"stations": []}}

    async def job_documents(simulation_id: str) -> dict[str, object]:
        return documents if simulation_id == SIMULATION_ID else {}

    monkeypatch.setattr(repository, "get_documents", job_documents)

    put = client.put("/api/v1/forecasts/us6000uee5", headers=_auth(), json=FORECAST)
    refused = client.put("/api/v1/forecasts/us0", headers=_auth(), json=FORECAST)
    listed = client.get("/api/v1/forecasts", headers=_auth())
    one = client.get("/api/v1/forecasts/us6000uee5", headers=_auth())
    missing = client.get("/api/v1/forecasts/us0", headers=_auth())

    assert (put.status_code, refused.status_code) == (204, 422)
    assert list(rows.forecasts) == ["us6000uee5"]
    assert listed.json()["forecasts"][0]["event"] == "us6000uee5"
    assert "documents" not in listed.json()["forecasts"][0]
    assert one.json()["mechanism"]["dip"] == 67.93
    assert one.json()["documents"] == documents
    assert missing.status_code == 404


def test_forecast_file_redirects_only_for_a_listed_file(
    client: TestClient, rows: _Rows, monkeypatch: pytest.MonkeyPatch
) -> None:
    rows.forecasts["us6000uee5"] = FORECAST
    monkeypatch.setattr(
        output_store,
        "presigned_url",
        lambda key, *, filename, cache_control=None: (
            f"https://storage.example/{key}?name={filename}&cache={cache_control}"
        ),
    )

    async def document(simulation_id: str, name: str) -> str | None:
        return (
            '{"stations": []}'
            if (simulation_id, name)
            == (
                SIMULATION_ID,
                "tides",
            )
            else None
        )

    monkeypatch.setattr(repository, "get_document", document)

    found = client.get(
        "/api/v1/forecasts/us6000uee5/files/max_height_grid",
        headers=_auth(),
        follow_redirects=False,
    )
    kept = client.get(
        "/api/v1/forecasts/us6000uee5/files/tides",
        headers=_auth(),
        follow_redirects=False,
    )
    unlisted = client.get(
        "/api/v1/forecasts/us6000uee5/files/station_records",
        headers=_auth(),
        follow_redirects=False,
    )

    assert found.status_code == 307
    assert found.headers["location"] == (
        "https://storage.example/forecasts/us6000uee5/max_height_grid"
        "?name=us6000uee5-max_height_grid&cache=None"
    )
    assert kept.status_code == 200
    assert kept.json() == {"stations": []}
    # A rerun replaces the forecast's job, so its documents are revalidated.
    assert kept.headers["cache-control"] == "no-cache"
    assert unlisted.status_code == 404


def test_a_legacy_job_takes_no_mechanism(client: TestClient) -> None:
    mechanism = {"strike": 10.0, "dip": 20.0, "rake": 90.0}

    response = client.post(
        "/api/v1/jobs",
        headers=_auth(),
        json={
            "simulation_id": SIMULATION_ID,
            "input": SAMPLE | {"mechanism": mechanism},
            "model": "legacy",
        },
    )

    assert response.status_code == 422


def test_job_events_maps_an_invalid_job_id_to_not_found(client: TestClient) -> None:
    response = client.get(
        "/api/v1/jobs/not-a-uuid/events",
        headers=_auth(),
    )

    assert response.status_code == 404


class _FakeListenerConnection:
    """Stands in for the dedicated asyncpg connection the SSE stream opens."""

    def __init__(self, *, notify: bool) -> None:
        self.notify = notify
        self.channels: list[str] = []
        self.closed = False

    async def add_listener(self, channel: str, callback: Callable[..., None]) -> None:
        self.channels.append(channel)
        if self.notify:
            callback(self, 0, channel, "")

    async def close(self) -> None:
        self.closed = True


@pytest.mark.asyncio
async def test_job_events_emits_a_terminal_snapshot_without_opening_a_listener(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    opened: list[object] = []

    async def status(_simulation_id: str) -> dict[str, Any]:
        return {"status": "completed", "outputs": ["result"]}

    async def connect() -> object:
        opened.append(object())
        return opened[-1]

    monkeypatch.setattr(routes, "_job_status", status)
    monkeypatch.setattr(routes_module.db, "connect", connect)

    response = await routes.job_events(SIMULATION_ID)
    chunks = [chunk async for chunk in response.body_iterator]

    assert len(chunks) == 1
    assert json.loads(cast(str, chunks[0])[len("data: ") : -2]) == {
        "simulation_id": SIMULATION_ID,
        "status": "completed",
        "outputs": ["result"],
    }
    assert opened == []


@pytest.mark.asyncio
async def test_job_events_emits_an_sse_error_for_an_unknown_job(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def unknown(_simulation_id: str) -> dict[str, Any]:
        raise HTTPException(status_code=404)

    monkeypatch.setattr(routes, "_job_status", unknown)

    response = await routes.job_events(SIMULATION_ID)
    chunks = [chunk async for chunk in response.body_iterator]

    assert chunks == ['event: error\ndata: {"error": "unknown job"}\n\n']


@pytest.mark.asyncio
async def test_job_events_reads_a_changed_snapshot_and_closes_the_listener(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    snapshots = iter(
        [
            {"status": "running", "step": "tsunami"},
            {"status": "completed", "step": "tsunami"},
        ]
    )
    connection = _FakeListenerConnection(notify=True)

    async def status(_simulation_id: str) -> dict[str, Any]:
        return next(snapshots)

    async def connect() -> _FakeListenerConnection:
        return connection

    monkeypatch.setattr(routes, "_job_status", status)
    monkeypatch.setattr(routes_module.db, "connect", connect)
    monkeypatch.setattr(routes_module.anyio, "current_time", lambda: 0.0)

    response = await routes.job_events(SIMULATION_ID)
    chunks = [chunk async for chunk in response.body_iterator]

    assert len(chunks) == 2
    assert '"status": "completed"' in chunks[1]
    assert connection.channels == ["tsdhn_job_4cfe522f7e7d46e096ca7b98743fb9f5"]
    assert connection.closed


@pytest.mark.asyncio
async def test_job_events_sends_keepalive_when_state_does_not_change(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    snapshot = {"status": "running", "step": "tsunami"}
    connection = _FakeListenerConnection(notify=False)
    snapshots = iter([snapshot, snapshot])
    clock = iter([0.0, 0.0, float("inf")])

    async def status(_simulation_id: str) -> dict[str, Any]:
        return next(snapshots)

    async def connect() -> _FakeListenerConnection:
        return connection

    monkeypatch.setattr(routes, "_job_status", status)
    monkeypatch.setattr(routes_module.db, "connect", connect)
    monkeypatch.setattr(routes_module.anyio, "current_time", lambda: next(clock))
    # Without a notification the stream falls through on the keepalive timeout.
    monkeypatch.setattr(routes_module, "_KEEPALIVE_SECONDS", 0.01)

    response = await routes.job_events(SIMULATION_ID)
    chunks = [chunk async for chunk in response.body_iterator]

    assert chunks[-1] == ": keepalive\n\n"
    assert connection.closed


@pytest.mark.asyncio
async def test_the_notification_bridge_collapses_a_burst_into_one_reread() -> None:
    wakeups: asyncio.Queue[None] = asyncio.Queue(maxsize=1)
    wakeups.put_nowait(None)

    assert await routes_module._wait_for_notification(wakeups) is True
    assert wakeups.empty()


@pytest.mark.asyncio
async def test_the_notification_bridge_reports_the_keepalive_timeout(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(routes_module, "_KEEPALIVE_SECONDS", 0.01)
    wakeups: asyncio.Queue[None] = asyncio.Queue(maxsize=1)

    assert await routes_module._wait_for_notification(wakeups) is False
