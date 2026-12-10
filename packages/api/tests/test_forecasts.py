import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest
import urllib3
from compute_catalogue import COMPUTE, Answer, Catalogue
from memory_bucket import Bucket

from api import forecasts
from api.compute_client import Compute
from api.core.storage import OutputStore
from api.usgs import QUERY, Usgs

DATA = Path(__file__).parent / "data"
EVENT = "us6000uee5"
# A day after the Attu event, the only oceanic one in the feed.
NOW = datetime(2026, 12, 6, 12, 0, tzinfo=UTC)
OUTPUTS = {"max_height_grid": "max_height.f32", "station_records": "records.json"}


_Answer = Answer


class _World:
    """USGS and the compute API as one HTTP pool sees them.

    A job runs to `outcome` on the first poll that follows it.
    """

    def __init__(self, bucket: Bucket, *, tensor: bool = True) -> None:
        self.bucket = bucket
        self.tensor = tensor
        self.outcome = "completed"
        self.refuse: int | None = None
        self.submitted: list[dict[str, Any]] = []
        self.jobs: dict[str, str] = {}
        self.catalogue = Catalogue()

    def request(self, method: str, url: str, json: Any = None, **_: Any) -> _Answer:
        if url.startswith(QUERY):
            return self._usgs(parse_qs(urlsplit(url).query))
        path = url.removeprefix(COMPUTE)
        if path.startswith("/forecasts"):
            return self.catalogue.request(method, path, json)
        if method == "POST" and path == "/jobs":
            return self._submit(json)
        job = path.split("/")[2]
        if path.endswith("/outputs"):
            outputs = [
                {"name": name, "filename": filename, "content_type": "x"}
                for name, filename in OUTPUTS.items()
            ]
            return _Answer(200, {"outputs": outputs})
        self.jobs[job] = self.outcome
        for filename in OUTPUTS.values():
            self.bucket.objects[f"simulations/{job}/outputs/{filename}"] = (
                filename.encode()
            )
        return _Answer(
            200,
            {
                "simulation_id": job,
                "status": self.outcome,
                "error": "diverged" if self.outcome == "failed" else None,
            },
        )

    def _usgs(self, query: dict[str, list[str]]) -> _Answer:
        if "eventid" not in query:
            return _Answer(200, json.loads((DATA / "usgs_feed.json").read_bytes()))
        detail = json.loads((DATA / "usgs_detail.json").read_bytes())
        if not self.tensor:
            del detail["properties"]["products"]["moment-tensor"]
        return _Answer(200, detail)

    def _submit(self, body: dict[str, Any]) -> _Answer:
        if self.refuse:
            return _Answer(self.refuse, {"detail": "no"})
        self.submitted.append(body)
        status = self.jobs.setdefault(body["simulation_id"], "queued")
        return _Answer(201, {"simulation_id": body["simulation_id"], "status": status})


def _poll(world: _World, store: OutputStore) -> int:
    http: Any = world
    return forecasts.poll(Usgs(http), Compute(http, COMPUTE, "token"), store, NOW)


def test_an_oceanic_event_gets_a_forecast_with_the_usgs_fault(
    bucket: Bucket, store: OutputStore
) -> None:
    world = _World(bucket)

    assert _poll(world, store) == 2

    # The Tibetan and Panamanian events are on land.
    [body] = world.submitted
    assert body["model"] == "forecast"
    assert body["simulation_id"] == forecasts.simulation_id(EVENT, "usgs")
    assert body["input"]["Mw"] == 7.4
    assert body["input"]["mechanism"] == {
        "strike": 233.13,
        "dip": 67.93,
        "rake": -17.12,
    }
    [entry] = world.catalogue.listed("forecasts")
    assert (entry["event"], entry["fault"], entry["status"]) == (
        EVENT,
        "usgs",
        "completed",
    )
    assert entry["files"] == sorted(OUTPUTS)
    # Only the grid is copied; the job row keeps the station records.
    assert bucket.objects[f"forecasts/{EVENT}/max_height_grid"] == b"max_height.f32"
    assert f"forecasts/{EVENT}/station_records" not in bucket.objects


def test_a_finished_forecast_is_left_alone(bucket: Bucket, store: OutputStore) -> None:
    world = _World(bucket)
    _poll(world, store)
    listed = world.catalogue.listed("forecasts")

    assert _poll(world, store) == 0
    assert len(world.submitted) == 1
    assert world.catalogue.listed("forecasts") == listed


def test_the_table_fault_is_replaced_once_usgs_publishes_a_tensor(
    bucket: Bucket, store: OutputStore
) -> None:
    world = _World(bucket, tensor=False)
    _poll(world, store)
    assert world.submitted[0]["input"]["mechanism"] is None
    assert world.catalogue.listed("forecasts")[0]["fault"] == "table"

    assert _poll(world, store) == 0
    world.tensor = True
    _poll(world, store)

    assert [body["simulation_id"] for body in world.submitted] == [
        forecasts.simulation_id(EVENT, "table"),
        forecasts.simulation_id(EVENT, "usgs"),
    ]
    [entry] = world.catalogue.listed("forecasts")
    assert (entry["fault"], entry["status"]) == ("usgs", "completed")


def test_a_failed_job_is_listed_with_its_error(
    bucket: Bucket, store: OutputStore
) -> None:
    world = _World(bucket)
    world.outcome = "failed"

    _poll(world, store)

    [entry] = world.catalogue.listed("forecasts")
    assert (entry["status"], entry["error"], entry["files"]) == (
        "failed",
        "diverged",
        [],
    )
    assert not any(key.startswith("forecasts/us") for key in bucket.objects)


def test_a_refused_job_is_listed_as_failed(bucket: Bucket, store: OutputStore) -> None:
    world = _World(bucket)
    world.refuse = 422

    _poll(world, store)

    [entry] = world.catalogue.listed("forecasts")
    assert entry["status"] == "failed"
    assert "422" in entry["error"]


def test_a_compute_outage_ends_the_poll(bucket: Bucket, store: OutputStore) -> None:
    world = _World(bucket)
    world.refuse = 503

    with pytest.raises(urllib3.exceptions.HTTPError, match="503"):
        _poll(world, store)
    assert world.catalogue.forecasts == {}
