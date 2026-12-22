import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

import h5py
import numpy as np
import pytest
import urllib3
from site_catalogue import API, SITE, Answer, Catalogue

from tsdhn_services.quakes import forecasts
from tsdhn_services.quakes.coast import Coast
from tsdhn_services.quakes.site import Site
from tsdhn_services.quakes.usgs import QUERY, Usgs

DATA = Path(__file__).parent / "data"
EVENT = "us6000uee5"
ATTU = (177.1494, 51.7693)
ATTU_ORIGIN = datetime(2026, 11, 30, 3, 7, 41, 480000, tzinfo=UTC)
# A day after the Attu event. The feed's Tibetan and Panamanian events are
# older than the revisit window.
NOW = ATTU_ORIGIN + timedelta(days=1)
OUTPUTS = {"max_height_grid": "max_height.f32", "station_records": "records.json"}


_Answer = Answer


class _World:
    """USGS and the site as one HTTP pool sees them.

    A job runs to `outcome` on the first poll that follows it. `sea` holds
    each epicentre's distance to the sea; one missing is inland.
    """

    def __init__(self, *, tensor: bool = True) -> None:
        self.tensor = tensor
        self.usgs_lists = True
        self.outcome = "completed"
        self.refuse: int | None = None
        self.submitted: list[dict[str, Any]] = []
        self.jobs: dict[str, str] = {}
        self.catalogue = Catalogue()
        self.sea: dict[tuple[float, float], float] = {ATTU: 0.0}

    def coast(self, lon: float, lat: float) -> float | None:
        return self.sea.get((lon, lat))

    def quake(self, number: int, **fields: Any) -> tuple[float, float]:
        """List an IGP quake on the site and return its epicentre."""
        quake = {
            "number": number,
            "origin": "2026-11-30T20:00:00Z",
            "lon": -77.5,
            "lat": -12.2,
            "depth": 30_000.0,
            "magnitude": 6.8,
            **fields,
        }
        self.catalogue.quakes[str(number)] = quake
        return quake["lon"], quake["lat"]

    def request(self, method: str, url: str, json: Any = None, **_: Any) -> _Answer:
        if url.startswith(QUERY):
            return self._usgs(parse_qs(urlsplit(url).query))
        path = url.removeprefix(API)
        if path.startswith(("/forecasts", "/quakes")):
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
            if not self.usgs_lists:
                return _Answer(200, {"features": []})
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


def _poll(world: _World, revision: str = "a1") -> int:
    http: Any = world
    return forecasts.poll(
        Usgs(http), Site(http, SITE, "token"), world.coast, NOW, revision
    )


def _id(event: str, fault: str, revision: str = "a1") -> str:
    return forecasts.simulation_id(event, fault, revision)


def test_an_offshore_event_gets_a_forecast_with_the_usgs_fault() -> None:
    world = _World()

    assert _poll(world) == 2

    [body] = world.submitted
    assert body["model"] == "forecast"
    assert body["simulation_id"] == _id(EVENT, "usgs")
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
    assert entry["trigger"] == {
        "source": "usgs",
        "magnitude": 7.4,
        "depth": 10.0,
        "sea": 0.0,
    }


def test_an_igp_quake_runs_only_when_it_passes_every_threshold() -> None:
    world = _World()
    world.usgs_lists = False
    coastal = world.quake(1, lon=-77.1, lat=-12.0)
    world.sea[coastal] = 12.34
    for offshore in (
        world.quake(2, lon=-77.2, magnitude=6.4),
        world.quake(3, lon=-77.3, depth=101_000.0),
        world.quake(4, lon=-77.4, origin="2026-11-26T20:00:00Z"),
    ):
        world.sea[offshore] = 0.0
    world.quake(5, lon=-70.0, lat=-15.0)

    _poll(world)

    [body] = world.submitted
    assert body["simulation_id"] == _id("igp1", "table")
    assert body["input"]["h"] == 30.0
    assert body["input"]["mechanism"] is None
    [entry] = world.catalogue.listed("forecasts")
    assert (entry["event"], entry["fault"], entry["place"]) == ("igp1", "table", "")
    assert entry["trigger"] == {
        "source": "igp",
        "magnitude": 6.8,
        "depth": 30.0,
        "sea": 12.3,
    }


def test_usgs_takes_over_the_forecast_of_an_igp_quake_it_lists() -> None:
    world = _World()
    world.usgs_lists = False
    igp_origin = ATTU_ORIGIN + timedelta(seconds=40)
    epicentre = world.quake(
        7, origin=igp_origin.strftime("%Y-%m-%dT%H:%M:%SZ"), lon=177.5, lat=51.5
    )
    world.sea[epicentre] = 0.0
    _poll(world)

    world.usgs_lists = True
    _poll(world)
    _poll(world)

    assert [body["simulation_id"] for body in world.submitted] == [
        _id("igp7", "table"),
        _id("igp7", "usgs"),
    ]
    [entry] = world.catalogue.listed("forecasts")
    assert (entry["event"], entry["fault"], entry["lon"]) == ("igp7", "usgs", ATTU[0])
    assert entry["trigger"]["source"] == "igp"


def test_usgs_is_preferred_to_igp_for_one_earthquake() -> None:
    world = _World()
    world.sea[world.quake(8, origin="2026-11-30T03:08:00Z", lon=177.0, lat=51.7)] = 0.0

    _poll(world)

    assert [body["simulation_id"] for body in world.submitted] == [_id(EVENT, "usgs")]


def test_an_inland_event_is_not_forecast() -> None:
    world = _World()
    world.sea.clear()

    assert _poll(world) == 0
    assert world.submitted == []


def test_a_finished_forecast_is_left_alone() -> None:
    world = _World()
    _poll(world)
    listed = world.catalogue.listed("forecasts")

    assert _poll(world) == 0
    assert len(world.submitted) == 1
    assert world.catalogue.listed("forecasts") == listed


def test_the_table_fault_is_replaced_once_usgs_publishes_a_tensor() -> None:
    world = _World(tensor=False)
    _poll(world)
    assert world.submitted[0]["input"]["mechanism"] is None
    assert world.catalogue.listed("forecasts")[0]["fault"] == "table"

    assert _poll(world) == 0
    world.tensor = True
    _poll(world)

    assert [body["simulation_id"] for body in world.submitted] == [
        _id(EVENT, "table"),
        _id(EVENT, "usgs"),
    ]
    [entry] = world.catalogue.listed("forecasts")
    assert (entry["fault"], entry["status"]) == ("usgs", "completed")
    assert entry["trigger"]["source"] == "usgs"


def test_a_failed_job_is_listed_with_its_error() -> None:
    world = _World()
    world.outcome = "failed"

    _poll(world)

    [entry] = world.catalogue.listed("forecasts")
    assert (entry["status"], entry["error"], entry["files"]) == (
        "failed",
        "diverged",
        [],
    )


def test_a_failed_forecast_runs_again_once_on_the_next_release() -> None:
    world = _World()
    world.outcome = "failed"
    _poll(world)
    assert _poll(world) == 0

    _poll(world, "b2")
    assert _poll(world, "b2") == 0
    world.outcome = "completed"
    _poll(world, "c3")
    assert _poll(world, "d4") == 0

    assert [body["simulation_id"] for body in world.submitted] == [
        _id(EVENT, "usgs", revision) for revision in ("a1", "b2", "c3")
    ]
    [entry] = world.catalogue.listed("forecasts")
    assert (entry["status"], entry["error"]) == ("completed", None)
    assert entry["trigger"]["source"] == "usgs"


def test_a_failed_forecast_keeps_its_fault_when_usgs_drops_the_quake() -> None:
    world = _World()
    world.outcome = "failed"
    _poll(world)
    world.usgs_lists = False
    world.quake(9, origin="2026-11-30T03:08:00Z", lon=ATTU[0], lat=ATTU[1])

    _poll(world, "b2")

    first, second = world.submitted
    assert second["simulation_id"] == _id(EVENT, "usgs", "b2")
    assert second["input"]["mechanism"] == first["input"]["mechanism"]


def test_a_refused_job_is_listed_as_failed() -> None:
    world = _World()
    world.refuse = 422

    _poll(world)

    [entry] = world.catalogue.listed("forecasts")
    assert entry["status"] == "failed"
    assert "422" in entry["error"]


def test_a_site_outage_ends_the_poll() -> None:
    world = _World()
    world.refuse = 503

    with pytest.raises(urllib3.exceptions.HTTPError, match="503"):
        _poll(world)
    assert world.catalogue.forecasts == {}


def test_the_coast_is_measured_to_the_nearest_sea_cell(tmp_path: Path) -> None:
    # Sea west of 0.0 E, land east of it, on a 0.1-degree grid near the
    # equator, where 0.1 degrees is about 11 km.
    lon = np.round(np.arange(-2.0, 2.05, 0.1), 2)
    lat = np.round(np.arange(-1.0, 1.05, 0.1), 2)
    elevation = np.where(lon < 0.0, -100, 200)[np.newaxis, :].repeat(lat.size, 0)
    path = tmp_path / "bathy.nc"
    with h5py.File(path, "w") as nc:
        nc["lon"] = lon
        nc["lat"] = lat
        nc["z"] = elevation.astype(np.int16)
    coast = Coast(path, 50.0)

    assert coast(-0.5, 0.0) == 0.0
    assert coast(0.2, 0.0) == pytest.approx(33.4, abs=0.1)
    assert coast(1.0, 0.0) is None
