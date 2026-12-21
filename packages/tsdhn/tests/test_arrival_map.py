"""The arrival-time map, drawn by tidemap."""

import json
from pathlib import Path

import numpy as np
import pytest

from tsdhn.legacy.render.arrival_map import draw_arrival_map
from tsdhn.legacy.render.meca import MecaSpec
from tsdhn_ttt import Bathymetry

MECA: MecaSpec = {
    "longitude": 282.5,
    "latitude": -12.0,
    "depth": 10.0,
    "strike": 329.0,
    "dip": 14.0,
    "rake": 98.0,
    "magnitude": 8.5,
}


def test_draw_arrival_map_draws_a_pdf_from_the_arrival_hours(tmp_path: Path) -> None:
    # A coarse Pacific 4 km deep, with land at its western column, and a wave
    # that reaches each node one hour per 10 degrees east of 120.
    lon = np.linspace(120.0, 300.0, 37)
    lat = np.linspace(-80.0, 89.0, 27)
    depth = np.full((lat.size, lon.size), -4000.0, dtype=np.float32)
    depth[:, 0] = np.nan
    bathymetry = Bathymetry(120.0, 300.0, -80.0, 89.0, 0, depth)
    hours = np.broadcast_to((lon - 120.0) / 10.0, depth.shape)
    hours = np.where(np.isnan(depth), np.nan, hours)

    draw_arrival_map(tmp_path, bathymetry, hours, MECA)

    assert (tmp_path / "ttt.pdf").read_bytes().startswith(b"%PDF")
    header = json.loads((tmp_path / "map-ttt.json").read_text())
    assert (header["width"], header["height"]) == (37, 27)
    assert (header["west"], header["north"]) == (120.0, 89.0)
    raw = np.fromfile(tmp_path / "map-ttt.u16", dtype="<u2").reshape(27, 37)
    assert (raw[:, 0] == header["nodata"]).all()
    assert raw[0, -1] * header["scale"] + header["offset"] == pytest.approx(18.0)
    spec = json.loads((tmp_path / "ttt.map.json").read_text())
    (ball,) = [layer for layer in spec["layers"] if layer["kind"] == "beachball"]
    assert ball["size_mm"] == pytest.approx(2.9 * 8.5 / 5)
    assert (ball["lon"], ball["lat"]) == (282.5, -12.0)
