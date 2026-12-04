"""The maximum-height map, drawn by tidemap."""

import json
import logging
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from tsdhn.constants import MAXOLA_GRID_KILOMETERS_PER_DEGREE
from tsdhn.render.maxola import (
    GridConfig,
    TidalStation,
    build_spec,
    generate_maxola_plot,
    load_stations,
    process_grid,
)

MECA_LINE = "210.25 -9.50 10 20 30 40 7.5 210 -9 event\n"


def _layers(spec: dict[str, Any], kind: str) -> list[dict[str, Any]]:
    return [layer for layer in spec["layers"] if layer["kind"] == kind]


def _write_tiny_run(work_dir: Path, config: GridConfig) -> None:
    zfolder = work_dir / "zfolder"
    zfolder.mkdir(parents=True)
    count = config.ncols * config.nrows
    np.savetxt(zfolder / "zmax_a.grd", np.linspace(0, 3, count, dtype=np.float32))
    (work_dir / "meca.dat").write_text(MECA_LINE, encoding="utf-8")


def test_grid_config_preserves_legacy_240_arcsecond_spacing() -> None:
    assert GridConfig().cellsize == pytest.approx(0.06666398478409057)


def test_the_map_region_is_the_outer_cell_edges() -> None:
    config = GridConfig()

    spec = build_spec(config, "g", [], None)

    region = spec["region"]
    assert region["west"] == pytest.approx(128.02777778)
    assert region["east"] == pytest.approx(128.02777778 + 2461 * config.cellsize)
    assert region["south"] == pytest.approx(-76.00555556)
    assert region["north"] == pytest.approx(-76.00555556 + 2056 * config.cellsize)


def test_the_map_marks_active_stations_the_mechanism_and_the_centre() -> None:
    meca = {
        "longitude": 210.25,
        "latitude": -9.5,
        "strike": 20.0,
        "dip": 30.0,
        "rake": 40.0,
        "magnitude": 7.5,
        "plot_longitude": 210.0,
        "plot_latitude": -9.0,
    }

    spec = build_spec(GridConfig(), "g", load_stations(), meca)

    (markers,) = _layers(spec, "markers")
    assert {p["label"] for p in markers["points"]} == {"TALA", "CALL", "MATA"}
    callao = next(p for p in markers["points"] if p["label"] == "CALL")
    assert callao["lon"] == pytest.approx(-77.1667 % 360 - 1)
    (ball,) = _layers(spec, "beachball")
    # GMT's meca -Sa0.23c: 2.3 mm across at Mw 5, in proportion to Mw.
    assert ball["size_mm"] == pytest.approx(2.3 * 7.5 / 5)
    assert ball["at"] == [210.0, -9.0]
    assert {t["text"] for t in _layers(spec, "text")} == {"+", "PACIFIC OCEAN"}


def test_a_ball_on_its_epicentre_has_no_offset() -> None:
    meca = {
        "longitude": 280.0,
        "latitude": -12.0,
        "strike": 329.0,
        "dip": 14.0,
        "rake": 98.0,
        "magnitude": 8.5,
        "plot_longitude": 0.0,
        "plot_latitude": 0.0,
    }

    (ball,) = _layers(build_spec(GridConfig(), "g", [], meca), "beachball")

    assert "at" not in ball


def test_no_active_station_leaves_out_the_markers(
    caplog: pytest.LogCaptureFixture,
) -> None:
    inactive = TidalStation(lon=210.0, lat=-10.0, code="X", name="x", active=False)

    with caplog.at_level(logging.WARNING):
        spec = build_spec(GridConfig(), "g", [inactive], None)

    assert _layers(spec, "markers") == []
    assert "No active tidal stations" in caplog.text


def test_generate_maxola_plot_draws_a_pdf_from_the_model_grid(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    config = GridConfig(ncols=40, nrows=30, dx=7412.9951096 * 60)
    monkeypatch.setattr("tsdhn.render.maxola.GridConfig", lambda: config)
    _write_tiny_run(tmp_path, config)

    generate_maxola_plot(tmp_path)

    assert (tmp_path / "maxola.pdf").read_bytes().startswith(b"%PDF")
    header = json.loads((tmp_path / "maxola.json").read_text())
    assert (header["width"], header["height"]) == (40, 30)
    assert header["west"] == pytest.approx(config.xllcorner + config.cellsize / 2)
    spec = json.loads((tmp_path / "maxola.map.json").read_text())
    assert _layers(spec, "grid")[0]["path"] == "maxola"


def test_load_stations_uses_package_resource(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)

    stations = load_stations()

    assert {station.code for station in stations if station.active} == {
        "TALA",
        "CALL",
        "MATA",
    }


def test_process_grid_returns_the_heights_north_row_first(tmp_path: Path) -> None:
    work_dir = tmp_path / "work"
    zfolder = work_dir / "zfolder"
    zfolder.mkdir(parents=True)
    np.savetxt(zfolder / "zmax_a.grd", np.arange(12, dtype=np.float32))

    grid_config = GridConfig(ncols=4, nrows=3, dx=MAXOLA_GRID_KILOMETERS_PER_DEGREE)
    grid = process_grid(work_dir, grid_config)

    # The solver writes columns from the south; the first row out is the north.
    np.testing.assert_allclose(
        grid,
        np.array(
            [
                [8.73, 9.82, 10.91, 12.0],
                [4.36, 5.45, 6.55, 7.64],
                [0.0, 1.09, 2.18, 3.27],
            ],
            dtype=np.float32,
        ),
    )
