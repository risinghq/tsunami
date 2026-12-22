import json
import math
from pathlib import Path

import h5py
import numpy as np
import pytest

from tsunami.domain import Grid
from tsunami.flood import Checkpoint
from tsunami.gauges import Placement
from tsunami.greens import Greens, geometry, write_greens
from tsunami.hazard.__main__ import PORTS
from tsunami.hazard.zone import zone
from tsunami.inundation.__main__ import main
from tsunami.inundation.box import Box
from tsunami.inundation.coast import Coast
from tsunami.inundation.geotiff import read_geotiff
from tsunami.inundation.nested import (
    Elevation,
    Ground,
    Inundation,
    inundate,
    read_ground,
)
from tsunami.inundation.topography import bilinear, merge, mosaic, write_topo
from tsunami.source.geo import EARTH_RADIUS
from tsunami.source.subfault import Subfault

DATA = Path(__file__).parent / "data" / "geotiff"


def _grid(lon: np.ndarray, lat: np.ndarray, depth: np.ndarray) -> Grid:
    return Grid(lon=lon.astype(float), lat=lat.astype(float), depth=depth)


def test_tiles_on_one_lattice_join_into_the_window() -> None:
    step = 1.0
    west = _grid(np.arange(0, 4), np.arange(0, 3), np.full((3, 4), 1.0))
    east = _grid(np.arange(4, 8), np.arange(0, 3), np.full((3, 4), 2.0))
    joined = mosaic([west, east], 2.0, 5.0, 1.0, 2.0)
    np.testing.assert_array_equal(joined.lon, [2, 3, 4, 5])
    np.testing.assert_array_equal(joined.lat, [1, 2])
    np.testing.assert_array_equal(joined.depth, [[1, 1, 2, 2]] * 2)

    with pytest.raises(ValueError, match="do not cover"):
        mosaic([west], 2.0, 5.0, 1.0, 2.0)
    shifted = _grid(np.arange(4, 8) + 0.5 * step, np.arange(0, 3), east.depth)
    with pytest.raises(ValueError, match="off the first tile's lattice"):
        mosaic([west, shifted], 2.0, 5.0, 1.0, 2.0)
    with pytest.raises(ValueError, match="no tiles"):
        mosaic([], 0.0, 1.0, 0.0, 1.0)


def test_bilinear_reproduces_a_plane_and_clamps_at_the_edges() -> None:
    lon, lat = np.arange(0.0, 5.0), np.arange(10.0, 14.0)
    plane = 2.0 * lon[None, :] - 3.0 * lat[:, None]
    grid = _grid(lon, lat, plane)
    x, y = np.array([0.25, 3.5, 4.0]), np.array([10.5, 12.75, 13.0])
    np.testing.assert_allclose(bilinear(grid, x, y), 2 * x - 3 * y)
    assert bilinear(grid, np.array([-9.0]), np.array([99.0]))[0] == plane[-1, 0]


def test_dem_sea_takes_bathymetry_and_land_keeps_the_dem() -> None:
    lon, lat = np.arange(0.0, 3.0), np.arange(0.0, 2.0)
    land = _grid(lon, lat, np.array([[0.0, -5.0, 0.0], [-2.0, 0.0, 0.0]]))
    sea = _grid(lon, lat, np.array([[40.0, 40.0, 0.2], [40.0, 40.0, 40.0]]))
    merged = merge(land, sea)
    # The 0.2 m the coarse grid gives is raised to the 1 m floor.
    np.testing.assert_array_equal(merged.depth, [[40, -5, 1], [-2, 40, 40]])

    # Bare ground replaces the DEM's land where it has a value, never its sea.
    ground = np.array([[-9.0, -3.0, np.nan], [np.nan, np.nan, np.nan]])
    merged = merge(land, sea, _grid(lon, lat, ground))
    np.testing.assert_array_equal(merged.depth, [[40, -3, 1], [-2, 40, 40]])

    # Terrain at its 30 m ceiling says only that the ground is higher.
    cliff = _grid(lon, lat, np.where(land.depth == -5, -80.0, land.depth))
    capped = _grid(lon, lat, np.full(land.depth.shape, -30.0))
    merged = merge(cliff, sea, capped)
    np.testing.assert_array_equal(merged.depth, [[40, -80, 1], [-2, 40, 40]])

    with pytest.raises(ValueError, match="not on the DEM's cells"):
        merge(land, sea, _grid(lon + 0.5, lat, ground))
    hole = _grid(lon, lat, np.where(land.depth == -5, np.nan, land.depth))
    with pytest.raises(ValueError, match="misses cells"):
        merge(hole, sea)


def _read_topotype3(path: Path) -> tuple[dict[str, float], np.ndarray]:
    lines = path.read_text().splitlines()
    header = {line.split()[1]: float(line.split()[0]) for line in lines[:6]}
    return header, np.loadtxt(lines[6:], ndmin=2)


def test_topography_reads_back_as_geoclaw_reads_topotype_3(tmp_path: Path) -> None:
    lon, lat = np.array([-77.0, -76.5, -76.0]), np.array([-12.5, -12.0])
    depth = np.array([[100.0, 0.0, -12.25], [50.0, -1.5, -30.0]])
    header, values = _read_topotype3(
        write_topo(tmp_path / "t.tt3", Grid(lon, lat, depth))
    )
    assert header == {
        "ncols": 3,
        "nrows": 2,
        "xllcenter": -77.0,
        "yllcenter": -12.5,
        "cellsize": 0.5,
        "nodata_value": -99999,
    }
    # The first row is the northernmost, in metres up.
    np.testing.assert_array_equal(values, [[-50, 1.5, 30], [-100, 0, 12.25]])

    with pytest.raises(ValueError, match="equal steps"):
        write_topo(tmp_path / "u.tt3", Grid(lon, np.array([0.0, 1.0]), depth))


def _etopo(path: Path) -> Path:
    # A one-degree global grid in ETOPO's layout, all of it sea 3 km deep.
    lon, lat = np.arange(-179.5, 180.0), np.arange(-89.5, 90.0)
    with h5py.File(path, "w") as nc:
        nc["lon"], nc["lat"] = lon, lat
        nc["z"] = np.full((lat.size, lon.size), -3000, dtype=np.int16)
    return path


# A box inside the DEM fixture, which lies inland near -76.16, -12.56.
BOX = ["-76.1660", "-76.1625", "-12.5598", "-12.5565"]


def _inputs(tmp_path: Path) -> list[str]:
    """Flags for a zone where only one subfault moves the sea at Chorrillos."""
    hot = 333
    time = np.arange(0.0, 3601.0, 600.0)
    heights = np.zeros((time.size, len(PORTS), 640))
    heights[2, [p.name for p in PORTS].index("Chorrillos"), hot] = 0.1
    placements = [Placement(p, 0, 0, p.lon, p.lat, 20.0, 0.0) for p in PORTS]
    write_greens(
        tmp_path / "zone.greens",
        Greens(time, heights, placements, 1.0, geometry(zone())),
    )
    etopo = _etopo(tmp_path / "etopo.nc")
    return [
        *("--etopo60", str(etopo), "--etopo15", str(etopo)),
        *("--dem", str(DATA / "glo30-tiled.tif")),
        *("--greens", str(tmp_path / "zone.greens")),
    ]


def test_setup_writes_a_run_for_the_scenario_highest_at_the_port(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # The chosen Mw 9.0 rupture must cover the one subfault that moves the sea.
    run = tmp_path / "run"
    box = BOX
    inputs = [*_inputs(tmp_path), "--out", str(run)]

    main(["setup", *inputs, "--mw", "9.0", "--box", *box])

    chosen = json.loads(capsys.readouterr().out)
    assert chosen["mw"] == 9.0
    assert chosen["peak"] == pytest.approx(0.1 * chosen["slip"])
    settings = json.loads((run / "run.json").read_text())
    cell = settings["finest"]
    assert cell == pytest.approx(1 / 3600)
    fgmax = settings["fgmax"]
    asked = dict(zip(["west", "east", "south", "north"], map(float, box), strict=True))
    assert fgmax == pytest.approx(asked, abs=cell / 2)
    # GeoClaw's finest cells, from the domain's corner and in fgmax, centre
    # on the DEM's pixels, so no cell averages a crest with its neighbours.
    pixels, _ = _read_topotype3(run / settings["topo"][-1])
    for corner, first in (("west", "xllcenter"), ("south", "yllcenter")):
        for edge in (settings["domain"][corner], fgmax[corner]):
            offset = (edge + cell / 2 - pixels[first]) / cell
            assert offset == pytest.approx(round(offset), abs=1e-6)
    levels = [(r["min_level"], r["max_level"]) for r in settings["regions"]]
    assert levels == [(1, 1), (1, 2), (1, 3), (4, 4)]
    assert (run / "setrun.py").exists()
    for name in settings["topo"]:
        header, _ = _read_topotype3(run / name)
        assert header["cellsize"] in (1.0, pytest.approx(1 / 3600))
    saved = np.load(run / "uplift.npz")
    assert saved["up"].shape == (saved["lat"].size, saved["lon"].size)
    assert np.abs(saved["up"]).max() > 1.0

    # Random slip on the same rupture, over bare ground with a missing pixel.
    terrain = ["--terrain", str(DATA / "glo30-zstd.tif")]
    peaks = []
    for percentile in ("10", "90"):
        rough = ["--percentile", percentile, *terrain]
        main(["setup", *inputs, "--mw", "9.0", "--box", *box, *rough])
        drawn = json.loads(capsys.readouterr().out)
        assert (drawn["first"], drawn["row"]) == (chosen["first"], chosen["row"])
        assert drawn["largest_slip"] > chosen["slip"]
        peaks.append(drawn["peak"])
    assert peaks[0] < chosen["peak"] < peaks[1]

    capsys.readouterr()
    refused = {
        "no gauge Nowhere": ["--mw", "9.0", "--port", "Nowhere"],
        "no scenario of Mw 7.0": ["--mw", "7.0"],
    }
    for message, flags in refused.items():
        with pytest.raises(SystemExit):
            main(["setup", *inputs, *flags])
        assert message in capsys.readouterr().err, message


def test_flood_saves_maxima_that_report_reads_back(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    run = tmp_path / "run"
    flags = [*_inputs(tmp_path), "--mw", "9.0", "--box", *BOX, "--hours", "0.003"]

    main(["flood", *flags, "--out", str(run)])

    flooded = json.loads(capsys.readouterr().out)
    assert flooded["mw"] == 9.0
    assert flooded["manning"] == 0.025
    saved = np.load(run / "maxima.npz")
    assert saved["surface"].shape == saved["bed"].shape
    assert saved["bed"].size > 0

    main(["report", str(run)])

    assert json.loads(capsys.readouterr().out) == flooded["flooding"]


def test_coast_file_holds_the_ground_a_run_would_read(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    etopo, dem = _etopo(tmp_path / "etopo.nc"), DATA / "glo30-tiled.tif"
    bare, out = DATA / "glo30-zstd.tif", tmp_path / "coast.h5"
    tiles = ["--etopo15", str(etopo), "--dem", str(dem)]
    terrain = ["--terrain", "bare", str(bare)]

    main(["coast", *tiles, *terrain, "--box", *BOX, "--out", str(out)])

    assert json.loads(capsys.readouterr().out)["models"] == ["glo30", "bare"]
    coast = Coast.read(out)
    box, domain = Box(*map(float, BOX)), Box(-80.0, -72.0, -16.0, -9.0)
    assert coast.box == box
    land, bare_land = [read_geotiff(dem)], [read_geotiff(bare)]
    for model, over in (("glo30", []), ("bare", bare_land)):
        read = read_ground(Elevation(etopo, [etopo], land, over), domain, box)
        kept = coast.on(read.coarse, model)
        for grid, expected in (
            (kept.approach, read.approach),
            (kept.fine, read.fine),
        ):
            np.testing.assert_array_equal(grid.lon, expected.lon)
            np.testing.assert_array_equal(grid.lat, expected.lat)
            np.testing.assert_allclose(grid.depth, expected.depth, atol=0.0051)
    with pytest.raises(ValueError, match="no ground gem15"):
        coast.on(read.coarse, "gem15")


def _fgmax(run: Path, bed: np.ndarray, depth: np.ndarray, step: float) -> None:
    rows, cols = bed.shape
    lat, lon = np.meshgrid(
        np.arange(rows) * step, np.arange(cols) * step, indexing="ij"
    )
    level, times = np.full(bed.size, 4.0), np.zeros(bed.size)
    table = np.column_stack(
        [lon.ravel(), lat.ravel(), level, bed.ravel(), depth.ravel(), times, times]
    )
    np.savetxt(run / "fgmax0001.txt", table)


def test_report_measures_flooding_on_land_dry_before_the_event(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # Three rows of a coast running north: sea in columns 0-2, land rising
    # one metre per column after. The sea comes four columns inland. One
    # point of column 7 sank 2 m and its bed now lies below sea level: it
    # was land, so its water counts. Column 9 was never reached.
    step = 0.001
    bed = np.tile(np.array([-9.0, -9, -9, 1, 2, 3, 4, 5, 6, 7]), (3, 1))
    depth = np.tile(np.array([30.0, 20, 9, 5, 4, 3, 2, 0, 0, -9999]), (3, 1))
    bed[1, 7], depth[1, 7] = -1.0, 1.5
    _fgmax(tmp_path, bed, depth, step)
    sink = np.zeros((3, 10))
    sink[1, 7] = -2.0
    np.savez(
        tmp_path / "uplift.npz",
        lon=np.arange(10) * step,
        lat=np.arange(3) * step,
        up=sink,
    )

    main(["report", str(tmp_path)])

    report = json.loads(capsys.readouterr().out)
    metre = EARTH_RADIUS * math.radians(step)
    assert report["deepest"] == 5.0
    assert report["deepest_at"][0] == pytest.approx(3 * step)
    # From the shore in column 2 to the sunken point in column 7.
    assert report["reach"] == pytest.approx(5 * metre / 1e3, rel=1e-4)
    assert report["reach_at"] == pytest.approx([7 * step, step])
    assert report["area"] == pytest.approx(13 * metre**2 / 1e6, rel=1e-4)

    # The two northern rows up to column 5: three flooded columns each.
    part = [-0.5 * step, 5.5 * step, 0.5 * step, 2.5 * step]
    main(["report", str(tmp_path), "--box", *(f"{edge:.6f}" for edge in part)])

    report = json.loads(capsys.readouterr().out)
    assert report["area"] == pytest.approx(6 * metre**2 / 1e6, rel=1e-4)
    assert report["reach"] == pytest.approx(3 * metre / 1e3, rel=1e-4)


def _shelf(box: Box, step: float) -> Grid:
    """A sea 400 m deep that shoals eastward onto a plain 4 m high at 77 W."""
    lon = np.arange(round(box.west / step), round(box.east / step) + 1) * step
    lat = np.arange(round(box.south / step), round(box.north / step) + 1) * step
    depth = np.clip(-4000.0 * (lon + 77.0), -4.0, 400.0)
    return _grid(lon, lat, np.tile(depth, (lat.size, 1)))


@pytest.mark.jit
def test_a_run_that_died_continues_to_the_same_numbers(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    box = Box(-77.03, -76.97, -12.03, -11.97)
    ground = Ground(
        _shelf(Box(-79.0, -75.0, -14.0, -10.0), 0.1),
        _shelf(box.grow(1.25), 0.05),
        _shelf(box.grow(0.01), 0.002),
    )
    fault = Subfault(-77.1, -12.0, 10e3, 340.0, 20.0, 90.0, 60e3, 30e3, 5.0)
    path = tmp_path / "flood.npz"
    seen: list[float] = []

    def flood(manning: float = 0.025, dies_at: float = np.inf) -> Inundation:
        def sample(time: float) -> None:
            seen.append(time)
            if time >= dies_at:
                raise InterruptedError

        seen.clear()
        return inundate(
            [fault],
            ground,
            box,
            300.0,
            manning=manning,
            on_sample=sample,
            checkpoint=Checkpoint(path, every=0.0),
        )

    whole = flood()
    assert np.nanmax(whole.depth - np.maximum(0.0, -whole.bed)) > 0.1
    assert not path.exists()

    with pytest.raises(InterruptedError):
        flood(dies_at=150.0)
    left = path.read_bytes()
    continued = flood()
    assert seen[0] == 150.0
    np.testing.assert_array_equal(continued.depth, whole.depth)
    np.testing.assert_array_equal(continued.level, whole.level)

    # The file of a run with other friction, and half a file.
    for content, manning in ((left, 0.03), (left[: len(left) // 2], 0.025)):
        path.write_bytes(content)
        flood(manning)
        assert seen[0] == 5.0
        assert "starting over" in caplog.text
        caplog.clear()

    # The file of a run in the other precision.
    path.write_bytes(left)
    monkeypatch.setattr("tsunami.inundation.nested.PRECISION", np.float64)
    flood()
    assert seen[0] == 5.0
    assert "starting over" in caplog.text
