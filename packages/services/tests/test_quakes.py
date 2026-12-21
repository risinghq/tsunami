import gzip
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
import urllib3
from site_catalogue import SITE, Catalogue

from tsdhn_services.quakes import main, maps
from tsdhn_services.quakes.aceldat import Aceldat
from tsdhn_services.quakes.site import Site
from tsunami.strongmotion import EVENTS, STATIONS

DATA = Path(__file__).parents[2] / "tsunami" / "tests" / "data"
RECORD = "/file/20260847_20261205_215535_TOC0A_PE.txt"
# A day after event 20260847; the other two events in the fixture are older
# than REVISIT.
NOW = datetime(2026, 12, 6, 21, 55, 35, tzinfo=UTC)


class _Answer:
    def __init__(self, status: int, data: bytes = b"") -> None:
        self.status = status
        self.data = data


class _Igp:
    """ACELDAT as the fixtures saw it: one record, for station TOC0A."""

    def __init__(self) -> None:
        self.stations = json.loads((DATA / "aceldat_stations.json").read_bytes())
        self.asked: list[tuple[str, bytes | None]] = []

    def request(
        self, method: str, url: str, body: bytes | None = None, **_: Any
    ) -> _Answer:
        self.asked.append((url, body))
        if url == EVENTS:
            return _Answer(200, (DATA / "aceldat_events.json").read_bytes())
        if url == STATIONS:
            return _Answer(200, json.dumps(self.stations).encode())
        if url.endswith(RECORD):
            return _Answer(
                200, gzip.decompress((DATA / "TOC0A_20260847.txt.gz").read_bytes())
            )
        return _Answer(404)

    def station_queries(self) -> int:
        return sum(url == STATIONS for url, _ in self.asked)


def _poll(igp: _Igp, catalogue: Catalogue, tmp_path: Path) -> int:
    source = Aceldat(igp, tmp_path)  # type: ignore[arg-type]
    site = Site(catalogue.client_pool(), SITE, "token")  # type: ignore[arg-type]
    return maps.poll(source, site, NOW)


def test_poll_maps_every_new_event_and_lists_it_newest_first(tmp_path: Path) -> None:
    catalogue = Catalogue()
    assert _poll(_Igp(), catalogue, tmp_path) == 3

    index = catalogue.listed("quakes")
    assert [quake["number"] for quake in index] == [20260847, 20260838, 20260830]
    quake = index[0]
    assert quake["origin"] == "2026-12-05T21:55:35Z"
    assert (quake["stations"], quake["records"], quake["error"]) == (8, 1, None)
    assert quake["regime"] in {"crustal", "interface", "slab"}
    assert quake["largest_pga"] > 0
    assert {"mmi.u16", "pga.u16", "pga.geojson", "psa3.geojson", "map.json"} <= set(
        quake["files"]
    )
    # Grids go up as files; every other file is a document of the row.
    for name in quake["files"]:
        if name.endswith(".u16"):
            assert catalogue.grids[f"20260847/{name}"]
        else:
            assert name in quake["documents"]
    assert quake["documents"]["pga.geojson"]["type"] == "FeatureCollection"
    assert all(key.endswith(".u16") for key in catalogue.grids)
    # Raw records are IGP's: only the values derived from them are published.
    assert list(tmp_path.iterdir()) == []


def test_poll_remaps_only_a_recent_event_whose_stations_changed(
    tmp_path: Path,
) -> None:
    igp = _Igp()
    catalogue = Catalogue()
    _poll(igp, catalogue, tmp_path)
    first = catalogue.listed("quakes")[0]["mapped_at"]

    igp.asked.clear()
    assert _poll(igp, catalogue, tmp_path) == 0
    # Only the recent event is asked for its stations again.
    assert igp.station_queries() == 1

    igp.stations["stats"] = igp.stations["stats"][1:]
    assert _poll(igp, catalogue, tmp_path) == 1
    index = catalogue.listed("quakes")
    assert [quake["number"] for quake in index] == [20260847, 20260838, 20260830]
    assert (index[0]["stations"], index[0]["records"]) == (7, 0)
    assert index[0]["mapped_at"] >= first


def test_an_event_that_cannot_be_mapped_is_listed_with_the_reason(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*_: Any) -> None:
        raise ValueError("no Vs30 grid")

    monkeypatch.setattr(maps, "shakemap", broken)

    catalogue = Catalogue()
    assert _poll(_Igp(), catalogue, tmp_path) == 3

    quake = catalogue.listed("quakes")[0]
    assert (quake["error"], quake["files"], quake["documents"]) == (
        "no Vs30 grid",
        [],
        {},
    )
    assert catalogue.grids == {}


def test_an_igp_outage_ends_the_poll_before_anything_is_published(
    tmp_path: Path,
) -> None:
    class Down(_Igp):
        def request(
            self, method: str, url: str, body: bytes | None = None, **_: Any
        ) -> _Answer:
            return _Answer(502)

    catalogue = Catalogue()
    with pytest.raises(urllib3.exceptions.HTTPError, match="502"):
        _poll(Down(), catalogue, tmp_path)
    assert (catalogue.grids, catalogue.quakes) == ({}, {})


def test_a_site_outage_ends_the_poll_before_anything_is_mapped(
    tmp_path: Path,
) -> None:
    igp, catalogue = _Igp(), Catalogue()
    catalogue.down = True

    with pytest.raises(urllib3.exceptions.HTTPError, match="503"):
        _poll(igp, catalogue, tmp_path)
    assert igp.asked == []


@pytest.mark.parametrize(
    ("env", "message"),
    [
        pytest.param({}, "TSDHN_SITE_URL is not set", id="no-site"),
        pytest.param(
            {"TSDHN_SITE_URL": "https://site.test", "TSDHN_QUAKE_POLL_SECONDS": "0"},
            "TSDHN_QUAKE_POLL_SECONDS is '0'",
            id="no-poll-interval",
        ),
    ],
)
def test_bad_settings_stop_the_service(env: dict[str, str], message: str) -> None:
    with pytest.raises(SystemExit, match=f"^error: {message}"):
        main.main(env)
