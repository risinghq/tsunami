import numpy as np
import pytest

import tsdhn.legacy.deform as deform_module
from tsdhn.legacy.fault_plane import FaultPlane, Window


def test_clip_anomalous_values_uses_greater_equal_threshold() -> None:
    # Values at or beyond 20 m are outliers, not values subject to a small
    # value floor. Keep the examples away from the float32 boundary.
    grid = np.array([19.9, 20.1, -19.9, -20.1, 0.5], dtype=np.float32)
    result = deform_module.clip_anomalous_values(grid)
    np.testing.assert_allclose(result, [19.9, 0.0, -19.9, 0.0, 0.5], atol=1e-4)


def test_ustrike_fz_and_udip_gz_finite_away_from_fault() -> None:
    q = np.array([1234.5], dtype=np.float32)
    cs = np.float32(0.9)
    sn = np.float32(0.3)
    xi = np.array([500.0], dtype=np.float32)
    et = np.array([300.0], dtype=np.float32)
    eps = np.float32(1.0e-8)
    rmu = np.float32(0.5)

    fz = deform_module._ustrike_fz(eps, rmu, q, cs, sn, xi, et)
    gz = deform_module._udip_gz(eps, rmu, q, cs, sn, xi, et)
    assert np.all(np.isfinite(fz))
    assert np.all(np.isfinite(gz))


def test_udip_gz_handles_q_near_zero() -> None:
    q = np.array([0.0], dtype=np.float32)
    cs = np.float32(0.9)
    sn = np.float32(0.3)
    xi = np.array([100.0], dtype=np.float32)
    et = np.array([200.0], dtype=np.float32)
    eps = np.float32(1.0e-8)
    rmu = np.float32(0.5)

    gz = deform_module._udip_gz(eps, rmu, q, cs, sn, xi, et)
    assert np.all(np.isfinite(gz))


def test_ustrike_fz_handles_ret_singular() -> None:
    # Exercise RET=R+ET=0, including the RDH branch.
    q = np.array([0.0], dtype=np.float32)
    cs = np.float32(0.9)
    sn = np.float32(0.3)
    xi = np.array([0.0], dtype=np.float32)
    et = np.array([-5.0], dtype=np.float32)
    eps = np.float32(1.0e-8)
    rmu = np.float32(0.5)

    fz = deform_module._ustrike_fz(eps, rmu, q, cs, sn, xi, et)
    assert np.all(np.isfinite(fz))


def test_compute_deform_grid_alaska_1964_shape() -> None:
    grid = deform_module.compute_deform_grid(
        I0=1180,
        J0=1988,
        D0=11.965752308065987,
        L0=575439.9373371573,
        W0=144543.97707459278,
        TH=247.0,
        DL=18.0,
        RD=90.0,
        HH=5000.0,
        IDS=1032,
        IDE=1249,
        JDS=1872,
        JDE=2056,
    )
    expected_rows = 1249 - 1032 + 1
    expected_cols = 2056 - 1872 + 1
    assert grid.shape == (expected_rows, expected_cols)
    assert np.all(np.isfinite(grid))
    assert grid.dtype == np.float32


def test_compute_deform_grid_accepts_a_zero_strike() -> None:
    grid = deform_module.compute_deform_grid(
        I0=1180,
        J0=1988,
        D0=11.965752308065987,
        L0=575439.9373371573,
        W0=144543.97707459278,
        TH=0.0,
        DL=18.0,
        RD=90.0,
        HH=5000.0,
        IDS=1032,
        IDE=1034,
        JDS=1872,
        JDE=1874,
    )

    assert grid.shape == (3, 3)
    assert np.all(np.isfinite(grid))


def test_uplift_clips_outliers_and_rounds_to_the_millimetre(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    plane = FaultPlane(
        i0=1180,
        j0=1987,
        slip_m=11.96,
        length_m=575439.9,
        width_m=144543.9,
        strike=247.0,
        dip=8.0,
        rake=90.0,
        top_depth_m=1941.7,
        window=Window(ids=1, ide=2, jds=1, jde=2),
    )
    seen: dict[str, float] = {}

    def fake_grid(**kwargs: float) -> np.ndarray:
        seen.update(kwargs)
        return np.array([[19.5004, 20.0], [-20.0, -0.0126]], dtype=np.float32)

    monkeypatch.setattr(deform_module, "compute_deform_grid", fake_grid)

    result = deform_module.uplift(plane)

    assert result.dtype == np.float32
    np.testing.assert_array_equal(
        result, np.array([[19.5, 0.0], [0.0, -0.013]], dtype=np.float32)
    )
    assert (seen["IDS"], seen["IDE"], seen["JDS"], seen["JDE"]) == (1, 2, 1, 2)
    assert (seen["I0"], seen["J0"], seen["HH"]) == (1180, 1987, 1941.7)
