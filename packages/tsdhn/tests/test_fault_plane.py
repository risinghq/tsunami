from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pytest

from tsdhn.domain import EarthquakeInput
from tsdhn.legacy.fault_plane import (
    Hypocentre,
    Window,
    _top_depth_m,
    _window,
    fault_plane,
)
from tsdhn.legacy.render.meca import meca_spec

MODEL_DIR = Path(__file__).resolve().parents[3] / "model"
TEST_DATA_DIR = Path(__file__).parent / "data"
ALASKA_1964 = Hypocentre(lon=-156.0, lat=56.0, depth_km=12.0, mw=9.0)


def test_the_hypocentre_keeps_the_decimals_hypo_dat_held() -> None:
    data = EarthquakeInput(
        Mw=8.06, h=12.6, lat0=-12.345, lon0=-77.126, origin=datetime.now(UTC)
    )

    assert Hypocentre.of(data) == Hypocentre(
        lon=-77.13, lat=-12.35, depth_km=13.0, mw=8.1
    )


def test_window_truncates_target_before_snapping() -> None:
    # The legacy integer window truncates the target before snapping it to a
    # grid cell. A fine grid makes truncation distinguishable from rounding.
    axis = np.array([9.0, 10.0, 11.0, 12.0])
    assert _window(axis, axis, xep=10.9, yep=10.9, l_km=0.0, mw=9.0) == Window(
        2, 2, 2, 2
    )


def test_a_negative_top_depth_becomes_5000_m() -> None:
    shallow = Hypocentre(lon=-156.0, lat=56.0, depth_km=0.1, mw=9.0)

    depth = _top_depth_m(shallow, xo=-153.36, yo=56.42, strike=247.0, dip=8.0)

    assert depth == 5000.0


def test_fault_plane_matches_real_captured_alaska_1964() -> None:
    plane = fault_plane(ALASKA_1964, MODEL_DIR)

    i0, j0, slip, length, width, strike, dip, rake, top = (
        float(t) for t in (TEST_DATA_DIR / "pfalla.inp").read_text().split()
    )
    assert (plane.i0, plane.j0) == (i0, j0)
    assert (plane.strike, plane.dip, plane.rake) == (strike, dip, rake)
    # The capture came from the Fortran, which computes in single precision.
    np.testing.assert_allclose(
        [plane.slip_m, plane.length_m, plane.width_m, plane.top_depth_m],
        [slip, length, width, top],
        rtol=2e-4,
    )
    assert plane.window == Window(ids=1021, ide=1246, jds=1861, jde=2056)


def test_the_maps_draw_the_mechanism_meca_dat_held() -> None:
    meca = meca_spec(ALASKA_1964, fault_plane(ALASKA_1964, MODEL_DIR))

    lon, lat, depth, strike, dip, rake, mw = (
        float(t) for t in (TEST_DATA_DIR / "meca.dat").read_text().split()[:7]
    )
    assert meca == {
        "longitude": lon,
        "latitude": lat,
        "depth": depth,
        "strike": strike,
        "dip": dip,
        "rake": rake,
        "magnitude": mw,
    }


def test_fault_plane_rejects_an_epicenter_outside_the_grid(tmp_path: Path) -> None:
    model_dir = tmp_path / "model"
    (model_dir / "bathy").mkdir(parents=True)
    (model_dir / "mecfoc.dat").symlink_to(MODEL_DIR / "mecfoc.dat")
    (model_dir / "bathy" / "ya.dat").symlink_to(MODEL_DIR / "bathy" / "ya.dat")
    (model_dir / "bathy" / "xa.dat").write_text("300.0\n301.0\n")

    with pytest.raises(RuntimeError, match="outside the computational grid"):
        fault_plane(ALASKA_1964, model_dir)
