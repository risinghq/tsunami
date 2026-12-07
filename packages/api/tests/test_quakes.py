import gzip
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
import urllib3
from memory_bucket import Bucket

from api import quakes
from api.core.storage import QUAKE_INDEX, OutputStore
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


def _poll(igp: _Igp, store: OutputStore, tmp_path: Path) -> int:
    source = quakes.Aceldat(igp, tmp_path)  # type: ignore[arg-type]
    return quakes.poll(source, store, NOW)


def test_poll_maps_every_new_event_and_lists_it_newest_first(
    bucket: Bucket, store: OutputStore, tmp_path: Path
) -> None:
    assert _poll(_Igp(), store, tmp_path) == 3

    index = bucket.index(QUAKE_INDEX)
    assert [quake["number"] for quake in index] == [20260847, 20260838, 20260830]
    quake = index[0]
    assert quake["origin"] == "2026-12-05T21:55:35Z"
    assert (quake["stations"], quake["records"], quake["error"]) == (8, 1, None)
    assert quake["regime"] in {"crustal", "interface", "slab"}
    assert quake["largest_pga"] > 0
    assert {"mmi.u16", "pga.u16", "pga.geojson", "psa3.geojson", "map.json"} <= set(
        quake["files"]
    )
    for name in quake["files"]:
        assert f"quakes/20260847/{name}" in bucket.objects
    # Raw records are IGP's: only the values derived from them are published.
    assert not any(key.endswith(".txt") for key in bucket.objects)
    assert list(tmp_path.iterdir()) == []


def test_poll_remaps_only_a_recent_event_whose_stations_changed(
    bucket: Bucket, store: OutputStore, tmp_path: Path
) -> None:
    igp = _Igp()
    _poll(igp, store, tmp_path)
    first = bucket.index(QUAKE_INDEX)[0]["mapped_at"]

    igp.asked.clear()
    assert _poll(igp, store, tmp_path) == 0
    # Only the recent event is asked for its stations again.
    assert igp.station_queries() == 1

    igp.stations["stats"] = igp.stations["stats"][1:]
    assert _poll(igp, store, tmp_path) == 1
    index = bucket.index(QUAKE_INDEX)
    assert [quake["number"] for quake in index] == [20260847, 20260838, 20260830]
    assert (index[0]["stations"], index[0]["records"]) == (7, 0)
    assert index[0]["mapped_at"] >= first


def test_an_event_that_cannot_be_mapped_is_listed_with_the_reason(
    bucket: Bucket,
    store: OutputStore,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def broken(*_: Any) -> None:
        raise ValueError("no Vs30 grid")

    monkeypatch.setattr(quakes, "shakemap", broken)

    assert _poll(_Igp(), store, tmp_path) == 3

    quake = bucket.index(QUAKE_INDEX)[0]
    assert (quake["error"], quake["files"]) == ("no Vs30 grid", [])
    assert list(bucket.objects) == [QUAKE_INDEX]


def test_an_igp_outage_ends_the_poll_before_anything_is_published(
    bucket: Bucket, store: OutputStore, tmp_path: Path
) -> None:
    class Down(_Igp):
        def request(
            self, method: str, url: str, body: bytes | None = None, **_: Any
        ) -> _Answer:
            return _Answer(502)

    with pytest.raises(urllib3.exceptions.HTTPError, match="502"):
        _poll(Down(), store, tmp_path)
    assert bucket.objects == {}
