"""The flood stage: its input, its refusals and the files it writes."""

import json
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import h5py
import numpy as np
import pytest
from pydantic import ValidationError

from tsdhn.coasts import FloodCoast, load_coasts
from tsdhn.domain import EarthquakeInput, Flood
from tsdhn.flood import require_flood, run_flood
from tsdhn.forecast import BATHYMETRY
from tsdhn.tides import load_tides
from tsunami.domain import Grid
from tsunami.flood import Checkpoint
from tsunami.gridfile import NODATA
from tsunami.inundation.box import Box
from tsunami.inundation.coast import Coast
from tsunami.inundation.geotiff import read_geotiff
from tsunami.inundation.nested import Ground, Inundation, Quake
from tsunami.scenario import Scenario

CALLAO = load_coasts()["callao"]
FLOOD = Flood(coast="callao", terrain="glo30")
SOURCE = Scenario(
    mw=8.8, lon=-78.0, lat=-12.5, depth=20e3, strike=328.0, dip=18.0, rake=90.0
)


def _grid(box: Box, step: float, depth: float) -> Grid:
    lon = np.arange(box.west, box.east + step / 2, step)
    lat = np.arange(box.south, box.north + step / 2, step)
    return Grid(lon=lon, lat=lat, depth=np.full((lat.size, lon.size), depth))


@pytest.fixture
def model_dir(tmp_path: Path) -> Path:
    """Half-degree bathymetry, and Callao with its land east of the middle."""
    folder = tmp_path / "model"
    sea = _grid(Box(-94.75, -60.25, -29.75, 4.75), 0.5, -4000.0)
    (folder / BATHYMETRY).parent.mkdir(parents=True)
    with h5py.File(folder / BATHYMETRY, "w") as nc:
        nc["lon"], nc["lat"], nc["z"] = sea.lon, sea.lat, sea.depth.astype(np.int16)

    fine = _grid(CALLAO.box.grow(0.02), 0.01, 10.0)
    fine.depth[:, fine.lon > -77.15] = -3.0
    (folder / CALLAO.file).parent.mkdir(parents=True)
    approach = _grid(CALLAO.box.grow(1.25), 0.1, 10.0)
    Coast(CALLAO.box, approach, {"glo30": fine}).write(folder / CALLAO.file)
    return folder


def _solver(depth: float, seen: dict[str, Any]) -> Callable[..., Inundation]:
    """A run that leaves the same water on every cell, on unmoved ground."""

    def inundate(
        faults: Sequence[Any],
        ground: Ground,
        box: Box,
        duration: float,
        *,
        on_sample: Callable[[float], None],
        checkpoint: Checkpoint,
    ) -> Inundation:
        seen.update(
            faults=faults, ground=ground, duration=duration, kept=checkpoint.path
        )
        for time in np.arange(0.0, duration + 1, duration / 400):
            on_sample(float(time))
        fine = ground.fine
        still = Grid(
            lon=ground.coarse.lon,
            lat=ground.coarse.lat,
            depth=np.zeros(ground.coarse.depth.shape),
        )
        water = np.full(fine.depth.shape, depth)
        return Inundation(
            box, Quake(still, still), fine, -fine.depth, water, water - fine.depth
        )

    return inundate


def test_the_water_on_land_is_written_for_the_box(
    model_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: dict[str, Any] = {}
    monkeypatch.setattr("tsdhn.flood.inundate", _solver(2.0, seen))
    fractions: list[float] = []

    run_flood(SOURCE, FLOOD, model_dir, tmp_path, fractions.append)

    assert fractions == [percent / 100 for percent in range(1, 101)]
    assert seen["duration"] > 3 * 3600
    assert seen["kept"] == tmp_path / "inundation.checkpoint.npz"
    assert seen["ground"].fine.depth.min() == pytest.approx(-3.0)
    folder = tmp_path / "inundation"
    summary = json.loads((folder / "flooding.json").read_text())
    assert (summary["coast"], summary["terrain"]) == ("callao", "glo30")
    assert (summary["datum"], summary["sea_level"]) == ("msl", 0)
    assert summary["deepest"] == 2.0
    assert summary["area"] > 0
    header = json.loads((folder / "flood.json").read_text())
    values = np.fromfile(folder / "flood.u16", dtype="<u2").reshape(
        header["height"], header["width"]
    )
    # The box is 0.14 degrees wide at 0.01, and its western half is sea.
    assert 14 <= header["width"] <= 15
    wet = values != NODATA
    assert not wet[:, :7].any()
    assert wet[:, 8:].all()
    assert values[wet] * header["scale"] == pytest.approx(2.0, rel=1e-3)
    tiff = read_geotiff(folder / "flood.tif")
    assert tiff.lon[[0, -1]] == pytest.approx([header["west"], header["east"]])
    assert tiff.lat[[0, -1]] == pytest.approx([header["south"], header["north"]])
    np.testing.assert_array_equal(np.isfinite(tiff.depth), wet)


@pytest.mark.parametrize("coast", load_coasts().values(), ids=lambda c: c.id)
def test_every_coast_has_a_high_water(coast: FloodCoast) -> None:
    assert 0 < load_tides()[coast.gauge].mhw < 1


def test_high_water_deepens_the_sea_and_lowers_the_land(
    model_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: dict[str, Any] = {}
    monkeypatch.setattr("tsdhn.flood.inundate", _solver(2.0, seen))
    flood = FLOOD.model_copy(update={"datum": "mhw"})

    run_flood(SOURCE, flood, model_dir, tmp_path, lambda _: None)

    tide = load_tides()["call"].mhw
    ground = seen["ground"]
    assert ground.coarse.depth.max() == pytest.approx(4000.0 + tide)
    assert ground.approach.depth.max() == pytest.approx(10.0 + tide)
    assert ground.fine.depth.min() == pytest.approx(-3.0 + tide)
    summary = json.loads((tmp_path / "inundation" / "flooding.json").read_text())
    assert (summary["datum"], summary["sea_level"]) == ("mhw", tide)


def test_a_coast_that_stays_dry_has_no_places(
    model_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("tsdhn.flood.inundate", _solver(np.nan, {}))

    run_flood(SOURCE, FLOOD, model_dir, tmp_path, lambda _: None)

    text = (tmp_path / "inundation" / "flooding.json").read_text()
    assert "NaN" not in text
    summary = json.loads(text)
    assert summary["area"] == 0
    assert summary["deepest_at"] is None
    assert summary["reach_at"] is None


def _input(lat: float, lon: float) -> EarthquakeInput:
    origin = datetime(2026, 1, 1, tzinfo=UTC)
    return EarthquakeInput(Mw=8.8, h=20.0, lat0=lat, lon0=lon, origin=origin)


def test_a_flood_needs_its_coast_file_and_a_near_source(
    model_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    require_flood(_input(-12.5, -78.0), FLOOD, model_dir)
    with pytest.raises(FileNotFoundError, match=r"coasts/pisco\.h5"):
        require_flood(
            _input(-12.5, -78.0), Flood(coast="pisco", terrain="glo30"), model_dir
        )
    # At the real bathymetry's 1' step a source in Japan needs coarser cells.
    monkeypatch.setattr("tsdhn.flood.spacing", lambda _: 1 / 60)
    require_flood(_input(-12.5, -78.0), FLOOD, model_dir)
    with pytest.raises(ValueError, match="too far to flood Callao"):
        require_flood(_input(38.3, 142.4), FLOOD, model_dir)


@pytest.mark.parametrize(
    ("coast", "terrain", "error"),
    [
        ("lima", "glo30", "no coast lima"),
        ("chimbote", "gem15", "chimbote has no terrain gem15"),
    ],
)
def test_a_flood_outside_the_catalogue_is_refused(
    coast: str, terrain: str, error: str
) -> None:
    with pytest.raises(ValidationError, match=error):
        Flood(coast=coast, terrain=terrain)
