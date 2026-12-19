import json
import shutil
import struct
from dataclasses import replace
from pathlib import Path

import h5py
import numpy as np
import pytest
from pisco_grid import pisco_ocean

from tsunami.domain import Grid
from tsunami.events.__main__ import main
from tsunami.events.catalogue import EVENTS, Coast, Port
from tsunami.events.flood import RADIUS, _clusters, summary
from tsunami.events.flood import main as flood_main
from tsunami.events.run import run, sources
from tsunami.observations.ncei import Mark

DATA = Path(__file__).parent / "data"


def test_an_event_runs_from_cached_inputs_to_a_report(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # The cache already holds the USGS Pisco model, its NCEI readings and
    # four hours of DART 32401, so nothing is downloaded.
    cache = tmp_path / "cache" / "pisco2007"
    cache.mkdir(parents=True)
    shutil.copy(DATA / "pisco.fsp", cache / "finite_fault.fsp")
    shutil.copy(DATA / "pisco_runups.json", cache / "runups.json")
    shutil.copy(DATA / "32401t2007.txt.gz", cache / "32401t2007.txt.gz")
    out = tmp_path / "results"

    main(
        [
            "pisco2007",
            "--bathymetry",
            str(pisco_ocean(tmp_path / "etopo.nc")),
            "--cache",
            str(tmp_path / "cache"),
            "--out",
            str(out),
            "--step",
            "30",
        ]
    )

    assert sorted(p.name for p in out.iterdir()) == [
        "pisco2007-bodywave.json",
        "pisco2007-jimenez.json",
        "pisco2007-rectangle.json",
        "pisco2007-usgs.json",
    ]
    report = json.loads((out / "pisco2007-usgs.json").read_text())
    stations = {s["name"]: s for s in report["stations"]}
    # Santa Barbara lies outside the domain.
    assert sorted(stations) == [
        "ARICA",
        "CALLAO LA PUNTA",
        "D32401 BPR, W-SW OF ARICA, CHILE",
    ]
    dart = stations["D32401 BPR, W-SW OF ARICA, CHILE"]
    # NCEI gives 00:41 on the 16th. The origin is 23:40:57 on the 15th.
    assert dart["ncei_arrival"] == 3603.0
    assert dart["fit"] is not None
    assert 0.0 < dart["model_arrival"] < 4 * 3600.0
    # The record's seismic spikes two to six minutes after the origin stay
    # out of the comparison.
    assert dart["fit"]["arrival_observed"] > 15 * 60.0
    assert stations["ARICA"]["fit"] is None
    assert stations["ARICA"]["cell_depth"] == 4000.0
    assert report["subfaults"] > 1
    rectangle = json.loads((out / "pisco2007-rectangle.json").read_text())
    assert rectangle["subfaults"] == 1
    # bodywave's Pisco plane: 10 cells along strike by 6 down dip.
    bodywave = json.loads((out / "pisco2007-bodywave.json").read_text())
    assert bodywave["subfaults"] == 60
    # Jimenez et al. (2014): eight 45 km squares.
    jimenez = json.loads((out / "pisco2007-jimenez.json").read_text())
    assert jimenez["subfaults"] == 8
    printed = capsys.readouterr().out
    assert "## Pisco, Peru, 2007 (Mw 8.0), usgs" in printed
    assert "| D32401 BPR, W-SW OF ARICA, CHILE | dart | 4000 | 60 |" in printed


def test_a_gauge_records_the_sea_from_its_level_at_the_origin(
    tmp_path: Path,
) -> None:
    # The uplift's tail moves the sea at every gauge at the origin by more
    # than a tenth of a millimetre. The gauges move with the ground, so that
    # is no wave.
    cache = tmp_path / "pisco2007"
    cache.mkdir()
    shutil.copy(DATA / "pisco_runups.json", cache / "runups.json")
    shutil.copy(DATA / "32401t2007.txt.gz", cache / "32401t2007.txt.gz")
    outcome = run(
        EVENTS["pisco2007"],
        "rectangle",
        pisco_ocean(tmp_path / "etopo.nc"),
        cache,
        step=0.5,
        threshold=1e-4,
    )
    assert outcome.stations
    assert all(s.model_arrival > 0.0 for s in outcome.stations)


def test_an_event_runs_from_the_sources_whose_model_it_has() -> None:
    assert sources(EVENTS["pisco2007"]) == (
        "usgs",
        "rectangle",
        "bodywave",
        "jimenez",
    )
    assert sources(EVENTS["maule2010"]) == ("usgs", "rectangle")
    # 1974 predates USGS finite faults.
    assert sources(EVENTS["lima1974"]) == ("rectangle", "jimenez")


def test_an_unknown_event_is_refused(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        main(["atlantis", "--bathymetry", "none.nc"])
    assert "unknown events: atlantis" in capsys.readouterr().err


def _coast(path: Path, step: float, west: float, east: float) -> Path:
    """Write an ETOPO-style cut of a straight coast at 76.25 W.

    200 m of sea lie west of it, a plain 40 cm high runs 10 km inland, and a
    60 m bluff lies beyond, with a hollow 5 m below sea level on it. The
    Pisco rectangle lifts the sea 70 km offshore and sinks this coast 30 cm,
    so the plain stays dry until the wave comes.
    """
    lon = np.arange(west, east, step) + step / 2
    lat = np.arange(-14.0, -12.8, step) + step / 2
    elevation = np.select([lon < -76.25, lon < -76.15], [-200.0, 0.4], 60.0)
    elevation = elevation * np.ones((lat.size, 1))
    hollow = (np.abs(lat + 13.4) < 0.02)[:, None] & (np.abs(lon + 76.03) < 0.02)
    elevation[hollow] = -5.0
    with h5py.File(path, "w") as nc:
        nc["lon"] = lon
        nc["lat"] = lat
        nc["z"] = elevation.astype(np.float32)
    return path


def _dem(path: Path, west: float, east: float, south: float, north: float) -> Path:
    """Write a 1 arc-second GeoTIFF of the same coast, with its sea at 0 m.

    The bounds are pixel corners. It is an uncompressed float32 strip, the
    least a Copernicus reader needs.
    """
    step = 1 / 3600
    lon = west + (np.arange(round((east - west) / step)) + 0.5) * step
    rows = round((north - south) / step)
    elevation = np.select([lon < -76.25, lon < -76.15], [0.0, 0.4], 60.0)
    pixels = np.tile(elevation, (rows, 1)).astype("<f4").tobytes()
    count = 11
    extra = 8 + 2 + 12 * count + 4
    scale, tiepoint = extra, extra + 24
    start = tiepoint + 48
    entries = [
        (256, 4, 1, struct.pack("<I", lon.size)),
        (257, 4, 1, struct.pack("<I", rows)),
        (258, 3, 1, struct.pack("<HH", 32, 0)),
        (259, 3, 1, struct.pack("<HH", 1, 0)),
        (273, 4, 1, struct.pack("<I", start)),
        (277, 3, 1, struct.pack("<HH", 1, 0)),
        (278, 4, 1, struct.pack("<I", rows)),
        (279, 4, 1, struct.pack("<I", len(pixels))),
        (339, 3, 1, struct.pack("<HH", 3, 0)),
        (33550, 12, 3, struct.pack("<I", scale)),
        (33922, 12, 6, struct.pack("<I", tiepoint)),
    ]
    ifd = struct.pack("<H", count)
    ifd += b"".join(struct.pack("<HHI", t, k, n) + v for t, k, n, v in entries)
    ifd += struct.pack("<I", 0)
    path.write_bytes(
        b"II"
        + struct.pack("<HI", 42, 8)
        + ifd
        + struct.pack("<3d", step, step, 0.0)
        + struct.pack("<6d", 0.0, 0.0, 0.0, west, north, 0.0)
        + pixels
    )
    return path


def test_marks_off_the_ports_get_a_nest_per_cluster_on_the_dem() -> None:
    coast = (-77.0, -76.0, -14.0, -13.0)
    port = Port("PISCO", (-76.30, -76.22, -13.42, -13.38))
    # One tile over the coast's western half.
    axis = np.linspace(-76.995, -76.505, 50)
    tile = Grid(axis, np.linspace(-13.995, -13.005, 100), np.zeros((100, 50)))
    survey = [
        Mark("PISCO", -76.26, -13.40, 3.0),  # in the port
        Mark("PISCO", -76.90, -13.80, 2.0),
        Mark("LAGUNA", -76.88, -13.78, 2.5),  # joins the mark above
        Mark("PISCO", -76.60, -13.30, 4.0),  # a cluster alone
        Mark("PARACAS", -76.20, -13.85, 1.0),  # off the tile
        Mark("FAR", -75.50, -13.50, 1.0),  # off the coast
    ]

    nests = _clusters(survey, (port,), (tile,), coast)

    assert [nest.name for nest in nests] == ["PISCO 2", "PISCO 3"]
    np.testing.assert_allclose(
        [nest.box for nest in nests],
        [(-76.93, -76.85, -13.83, -13.75), (-76.63, -76.57, -13.33, -13.27)],
    )
    assert _clusters(survey[:1], (port,), (tile,), coast) == []


@pytest.mark.jit
def test_a_coastal_run_scores_its_gauge_and_survey_marks(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    box = (-76.7, -76.0, -13.6, -13.2)
    # The port's bay reaches 0.15 degrees past it, still inside the coast.
    port = Port("Pisco", (-76.30, -76.22, -13.42, -13.38))
    coast = Coast(box=box, hours=0.5, ports=(port,))
    pisco = replace(EVENTS["pisco2007"], coast=coast, records={})
    monkeypatch.setitem(EVENTS, "pisco2007", pisco)
    cache = tmp_path / "observations" / "pisco2007"
    cache.mkdir(parents=True)
    day = {"year": 2007, "month": 8, "day": 15}
    gauge = {**day, "typeMeasurementId": 2, "hour": 23, "minute": 40}
    survey = {**day, "typeMeasurementId": 4}
    items = [
        {
            **gauge,
            "locationName": "PISCO GAUGE",
            "longitude": -76.5,
            "latitude": -13.4,
            "arrDay": 15,
            "arrHour": 23,
            "arrMin": 50,
            "runupHt": 1.5,
        },
        {
            **survey,
            "locationName": "PLAIN",
            "longitude": -76.24,
            "latitude": -13.4,
            "runupHt": 3.0,
        },
        {
            **survey,
            "locationName": "BLUFF",
            "longitude": -76.02,
            "latitude": -13.4,
            "runupHt": 4.0,
        },
        {
            **survey,
            "locationName": "LAGOON",
            "longitude": -76.24,
            "latitude": -13.32,
            "runupHt": 2.5,
        },
        {
            **survey,
            "locationName": "UNMEASURED",
            "longitude": -76.24,
            "latitude": -13.3,
            "runupHt": None,
        },
        {
            **survey,
            "locationName": "OUTSIDE",
            "longitude": -75.9,
            "latitude": -13.4,
            "runupHt": 2.0,
        },
    ]
    (cache / "runups.json").write_text(json.dumps({"items": items}))
    bathymetry = _coast(tmp_path / "etopo60.nc", 1 / 60, -77.5, -75.2)
    tile = _coast(tmp_path / "etopo15.nc", 1 / 240, -76.8, -75.9)
    elsewhere = tmp_path / "elsewhere.nc"
    with h5py.File(elsewhere, "w") as nc:
        nc["lon"] = np.arange(-70.0, -69.0, 1 / 240)
        nc["lat"] = np.arange(-20.0, -19.0, 1 / 240)
        nc["z"] = np.zeros((240, 240), dtype=np.float32)

    flood_main(
        [
            "pisco2007",
            "--source",
            "rectangle",
            "--bathymetry",
            str(bathymetry),
            "--etopo15",
            str(tile),
            str(elsewhere),
            "--dem",
            str(_dem(tmp_path / "dem.tif", -76.31, -76.20, -13.43, -13.28)),
            # Bare ground on the DEM's own cells, so every nest takes it.
            "--terrain",
            str(_dem(tmp_path / "ground.tif", -76.31, -76.20, -13.43, -13.28)),
            "--cache",
            str(tmp_path / "observations"),
            "--out",
            str(tmp_path / "results"),
        ]
    )

    out = tmp_path / "results" / "pisco2007-rectangle-flood.json"
    report = json.loads(out.read_text())
    # The DEM covers the lagoon mark, so it gets a nest; it ends short of the
    # bluff mark, which stays on the coast grid.
    assert set(report["grids"]) == {
        "coast",
        "Pisco bay",
        "Pisco",
        "LAGOON bay",
        "LAGOON",
    }
    (harbour,) = report["harbours"]
    # The gauge lies outside the port, so the coast grid scores it.
    assert (harbour["name"], harbour["grid"]) == ("PISCO GAUGE", "coast")
    assert harbour["ncei"] == 1.5
    assert np.isnan(harbour["record"])
    assert harbour["model"] > 0.0
    assert 0.0 < harbour["minutes"] <= 30.0
    # A mark without a height and one outside the coast are not scored.
    plain, bluff, lagoon = report["marks"]
    assert (plain["name"], plain["on_land"], plain["distance"]) == ("PLAIN", True, 0)
    assert (plain["grid"], bluff["grid"]) == ("Pisco", "coast")
    assert plain["model"] > 0.0
    assert (lagoon["grid"], lagoon["on_land"]) == ("LAGOON", True)
    # No flooded land lies near the bluff, so it reads the nearest wet cell.
    # The hollow beside it is not sea, so that cell is the sea past the plain.
    assert (bluff["name"], bluff["on_land"]) == ("BLUFF", False)
    assert bluff["distance"] > RADIUS
    assert bluff["model"] > 0.0
    ratios = [plain["model"] / 3.0, bluff["model"] / 4.0, lagoon["model"] / 2.5]
    assert report["summary"]["marks"] == 3
    assert report["summary"]["median"] == pytest.approx(np.median(ratios))
    close = [1 / 1.5 < ratio < 1.5 for ratio in ratios]
    assert report["summary"]["within"] == pytest.approx(np.mean(close))
    assert summary([]) == {"marks": 0}
    assert "PISCO GAUGE (coast): model" in capsys.readouterr().out
