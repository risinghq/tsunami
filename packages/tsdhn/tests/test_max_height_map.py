"""The maximum-height map, drawn by tidemap."""

import json
import logging
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from tsdhn.legacy.render.max_height_map import (
    CELL_DEGREES,
    WEST_EDGE,
    build_spec,
    cell_centres,
    draw_max_height_map,
    map_grid,
)
from tsdhn.legacy.render.meca import MecaSpec
from tsdhn.stations import Station, load_stations

MECA: MecaSpec = {
    "longitude": 210.25,
    "latitude": -9.5,
    "depth": 10.0,
    "strike": 20.0,
    "dip": 30.0,
    "rake": 40.0,
    "magnitude": 7.5,
}


def _layers(spec: dict[str, Any], kind: str) -> list[dict[str, Any]]:
    return [layer for layer in spec["layers"] if layer["kind"] == kind]


def test_cells_keep_the_legacy_240_arcsecond_spacing() -> None:
    assert pytest.approx(0.06666398478409057) == CELL_DEGREES


def test_the_map_shows_the_hemisphere_about_the_pacific_centre() -> None:
    # GMT draws -JA over a lon/lat region as the whole hemisphere.
    spec = build_spec("g", [], MECA)

    assert spec["projection"] == {"kind": "azimuthal", "lon": 210.0, "lat": -10.0}
    assert "region" not in spec


def test_the_map_marks_active_stations_the_mechanism_and_the_centre() -> None:
    spec = build_spec("g", load_stations(), MECA)

    (markers,) = _layers(spec, "markers")
    assert {p["label"] for p in markers["points"]} == {"TALA", "CALL", "MATA"}
    callao = next(p for p in markers["points"] if p["label"] == "CALL")
    assert callao["lon"] == pytest.approx(-77.1667 % 360 - 1)
    (ball,) = _layers(spec, "beachball")
    # GMT's meca -Sa0.23c: 2.3 mm across at Mw 5, in proportion to Mw.
    assert ball["size_mm"] == pytest.approx(2.3 * 7.5 / 5)
    assert (ball["lon"], ball["lat"]) == (210.25, -9.5)
    assert {t["text"] for t in _layers(spec, "text")} == {"+", "PACIFIC OCEAN"}


def test_no_active_station_leaves_out_the_markers(
    caplog: pytest.LogCaptureFixture,
) -> None:
    inactive = Station(
        name="x", lon=210.0, lat=-10.0, code="X", gauge="x", active=False
    )

    with caplog.at_level(logging.WARNING):
        spec = build_spec("g", [inactive], MECA)

    assert _layers(spec, "markers") == []
    assert "No active tidal stations" in caplog.text


def test_map_grid_puts_the_north_row_first_and_scales_to_12_m() -> None:
    # The solver holds heights as (lon, lat) with latitude rising.
    zmax = np.arange(12, dtype=np.float32).reshape((4, 3), order="F")

    np.testing.assert_array_equal(
        map_grid(zmax),
        np.array(
            [
                [8.73, 9.82, 10.91, 12.0],
                [4.36, 5.45, 6.55, 7.64],
                [0.0, 1.09, 2.18, 3.27],
            ],
            dtype=np.float32,
        ),
    )


def test_a_flat_sea_maps_to_zero() -> None:
    np.testing.assert_array_equal(map_grid(np.zeros((2, 2))), np.zeros((2, 2)))


def test_draw_max_height_map_draws_a_pdf_from_the_heights(tmp_path: Path) -> None:
    zmax = np.linspace(0, 3, 40 * 30, dtype=np.float32).reshape((40, 30))

    draw_max_height_map(tmp_path, zmax, MECA)

    assert (tmp_path / "maxola.pdf").read_bytes().startswith(b"%PDF")
    header = json.loads((tmp_path / "maxola.json").read_text())
    assert (header["width"], header["height"]) == (40, 30)
    assert header["west"] == pytest.approx(WEST_EDGE + CELL_DEGREES / 2)
    assert (header["west"], header["east"], header["south"], header["north"]) == (
        pytest.approx(cell_centres((30, 40)))
    )
    spec = json.loads((tmp_path / "maxola.map.json").read_text())
    assert _layers(spec, "grid")[0]["path"] == "maxola"
