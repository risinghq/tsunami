"""The arrival-time map, drawn by tidemap."""

import json
from pathlib import Path

import numpy as np
import pytest

from tsdhn.render.point_ttt import generate_ttt_map
from tsdhn.render.ttt_inverso import WORLD_BATHYMETRY
from tsdhn_ttt import Bathymetry, write_bathymetry, write_travel_times

MECA_LINE = "-77.5 -12.0 10 329 14 98 8.5 0 0 event\n"


def _write_run(work_dir: Path, model_dir: Path) -> None:
    # A coarse Pacific 4 km deep, with land at its western column, and a wave
    # that reaches each node one hour per 10 degrees east of 120.
    lon = np.linspace(120.0, 300.0, 37)
    lat = np.linspace(-80.0, 89.0, 27)
    depth = np.full((lat.size, lon.size), -4000.0, dtype=np.float32)
    depth[:, 0] = np.nan
    bathymetry = Bathymetry(120.0, 300.0, -80.0, 89.0, 0, depth)
    hours = np.broadcast_to((lon - 120.0) / 10.0, depth.shape).astype(np.float32)
    hours = np.where(np.isnan(depth), np.nan, hours)
    work_dir.mkdir()
    world = model_dir / WORLD_BATHYMETRY
    world.parent.mkdir(parents=True)
    write_bathymetry(world, bathymetry)
    write_travel_times(work_dir / "ttt.b", bathymetry, hours, (-77.5, -12.0), 4.88)
    (work_dir / "meca.dat").write_text(MECA_LINE, encoding="utf-8")


def test_generate_ttt_map_draws_a_pdf_from_the_model_grids(tmp_path: Path) -> None:
    work_dir = tmp_path / "work"
    _write_run(work_dir, tmp_path / "model")

    generate_ttt_map(work_dir, tmp_path / "model")

    assert (work_dir / "ttt.pdf").read_bytes().startswith(b"%PDF")
    header = json.loads((work_dir / "map-ttt.json").read_text())
    assert (header["width"], header["height"]) == (37, 27)
    assert (header["west"], header["north"]) == (120.0, 89.0)
    raw = np.fromfile(work_dir / "map-ttt.u16", dtype="<u2").reshape(27, 37)
    assert (raw[:, 0] == header["nodata"]).all()
    assert raw[0, -1] * header["scale"] + header["offset"] == pytest.approx(18.0)
    spec = json.loads((work_dir / "ttt.map.json").read_text())
    (ball,) = [layer for layer in spec["layers"] if layer["kind"] == "beachball"]
    assert ball["size_mm"] == pytest.approx(2.9 * 8.5 / 5)


def test_generate_ttt_map_names_a_missing_input(tmp_path: Path) -> None:
    work_dir = tmp_path / "work"
    work_dir.mkdir()

    with pytest.raises(FileNotFoundError, match=r"cortado\.i2"):
        generate_ttt_map(work_dir, tmp_path / "model")
