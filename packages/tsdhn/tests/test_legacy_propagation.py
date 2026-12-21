import math
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pytest

import tsdhn.legacy.propagation as tsunami_module
from tsdhn.constants import STANDARD_GRAVITY_M_PER_S2, TSUNAMI_SOLVER_EARTH_RADIUS_M
from tsdhn.legacy.fault_plane import Window

MODEL_DIR = Path(__file__).resolve().parents[3] / "model"


def test_hmn_staggered_averages_and_edges() -> None:
    h = np.array([[1.0, 2.0], [3.0, 4.0], [5.0, 6.0]], dtype=np.float32)
    hm, hn = tsunami_module._hmn(h)
    np.testing.assert_array_equal(
        hm, np.array([[2.0, 3.0], [4.0, 5.0], [5.0, 6.0]], dtype=np.float32)
    )
    np.testing.assert_array_equal(
        hn, np.array([[1.5, 2.0], [3.5, 4.0], [5.5, 6.0]], dtype=np.float32)
    )


def test_prelim_factors_match_formulas() -> None:
    hm = np.full((3, 4), 1000.0, dtype=np.float32)
    hn = np.full((3, 4), 2000.0, dtype=np.float32)
    rx, cj, xx, yy = tsunami_module._prelim(hm, hn)

    delta = 240.0 / 3600.0
    da = math.pi * delta / 180.0
    rz0 = math.radians(-76.006)
    assert rx[0] == pytest.approx(
        3.0 / (TSUNAMI_SOLVER_EARTH_RADIUS_M * math.cos(rz0) * da), rel=1e-5
    )
    assert cj[0] == pytest.approx(math.cos(rz0 + da / 2.0), rel=1e-5)
    # A later latitude catches changes to the repeated float32 angle step.
    assert rx[3] == pytest.approx(
        3.0 / (TSUNAMI_SOLVER_EARTH_RADIUS_M * math.cos(rz0 + 3 * da) * da),
        rel=1e-5,
    )

    np.testing.assert_allclose(
        xx, rx[np.newaxis, :4] * np.float32(STANDARD_GRAVITY_M_PER_S2) * hm, rtol=1e-6
    )
    np.testing.assert_allclose(
        yy,
        3.0 * STANDARD_GRAVITY_M_PER_S2 * hn / (TSUNAMI_SOLVER_EARTH_RADIUS_M * da),
        rtol=1e-5,
    )


def test_mass_step_hand_computed() -> None:
    # These values are calculated directly from the continuity equation.
    h = np.full((3, 3), 100.0, dtype=np.float32)
    h[2, 2] = -5.0
    rx = np.full(3, 0.5, dtype=np.float32)
    cj = np.ones(3, dtype=np.float32)
    z1 = np.zeros((3, 3), dtype=np.float32)
    m1 = np.zeros((3, 3), dtype=np.float32)
    n1 = np.zeros((3, 3), dtype=np.float32)
    m1[1, 1] = 1.0
    m1[2, 1] = 2.0
    z2 = np.full((3, 3), 9.0, dtype=np.float32)
    tsunami_module._mass(z1, z2, m1, n1, h, rx, cj)

    assert z2[1, 1] == np.float32(-0.5)
    assert z2[2, 1] == np.float32(-0.5)
    assert z2[1, 2] == np.float32(0.0)
    assert z2[2, 2] == np.float32(0.0)
    # Sentinels show that the first Fortran row and column were not written.
    assert np.all(z2[0, :] == np.float32(9.0))
    assert np.all(z2[:, 0] == np.float32(9.0))


def test_mass_flushes_small_values_to_zero() -> None:
    h = np.full((3, 3), 100.0, dtype=np.float32)
    rx = np.full(3, 0.5, dtype=np.float32)
    cj = np.ones(3, dtype=np.float32)
    z1 = np.zeros((3, 3), dtype=np.float32)
    m1 = np.zeros((3, 3), dtype=np.float32)
    n1 = np.zeros((3, 3), dtype=np.float32)
    m1[1, 1] = np.float32(1.6e-5)
    z2 = np.empty((3, 3), dtype=np.float32)
    tsunami_module._mass(z1, z2, m1, n1, h, rx, cj)
    assert z2[1, 1] == np.float32(0.0)


def test_mmnt_wet_pair_condition_and_flush() -> None:
    h = np.full((3, 3), 100.0, dtype=np.float32)
    h[2, 2] = -5.0
    xx = np.full((3, 3), 0.25, dtype=np.float32)
    yy = np.full((3, 3), 0.125, dtype=np.float32)
    z2 = np.zeros((3, 3), dtype=np.float32)
    z2[2, 1] = 2.0
    z2[1, 2] = 4.0
    m1 = np.zeros((3, 3), dtype=np.float32)
    n1 = np.zeros((3, 3), dtype=np.float32)
    m2 = np.full((3, 3), 9.0, dtype=np.float32)
    n2 = np.full((3, 3), 9.0, dtype=np.float32)
    tsunami_module._mmnt(z2, m1, m2, n1, n2, h, xx, yy)

    assert m2[1, 1] == np.float32(-0.5)
    assert m2[1, 2] == np.float32(0.0)
    assert n2[1, 1] == np.float32(-0.5)
    assert n2[2, 1] == np.float32(0.0)
    # Sentinels protect the two staggered outer edges from unexpected writes.
    assert np.all(m2[2, :] == np.float32(9.0))
    assert np.all(n2[:, 2] == np.float32(9.0))


def test_bout_radiation_sign_and_corner_order() -> None:
    # Outgoing flow radiates positive elevation and incoming flow flips the
    # sign. At corners, the second edge pass wins.
    ia = ja = 4
    h = np.full((ia, ja), 100.0, dtype=np.float32)
    m_prev = np.zeros((ia, ja), dtype=np.float32)
    n_prev = np.zeros((ia, ja), dtype=np.float32)
    n_prev[1, 1] = 7.0
    n_prev[2, 1] = -7.0
    z2 = np.zeros((ia, ja), dtype=np.float32)
    tsunami_module._bout(z2, m_prev, n_prev, h)

    cc = math.sqrt(STANDARD_GRAVITY_M_PER_S2 * 100.0)
    assert z2[2, 1] == pytest.approx(7.0 / cc, rel=1e-6)
    # The second edge pass overwrites the corner with its independent value.
    assert z2[1, 1] == pytest.approx(3.5 / cc, rel=1e-6)


def test_bout_skips_dry_cells() -> None:
    ia = ja = 4
    h = np.full((ia, ja), 100.0, dtype=np.float32)
    h[2, 1] = -50.0
    h[1, 2] = -50.0
    m_prev = np.zeros((ia, ja), dtype=np.float32)
    n_prev = np.zeros((ia, ja), dtype=np.float32)
    z2 = np.full((ia, ja), 0.25, dtype=np.float32)
    tsunami_module._bout(z2, m_prev, n_prev, h)
    assert z2[2, 1] == np.float32(0.25)
    assert z2[1, 2] == np.float32(0.25)


def test_read_tidal_dat_real_file() -> None:
    ip, jp = tsunami_module._read_tidal_dat(MODEL_DIR / "tidal.dat")
    assert ip.shape == (17,)
    assert (ip[0], jp[0]) == (2272, 1088)
    assert (ip[-1], jp[-1]) == (2425, 864)


def test_read_grid_a_applies_shallow_water_floor(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(tsunami_module, "IA", 2)
    monkeypatch.setattr(tsunami_module, "JA", 2)
    path = tmp_path / "grid_a.grd"
    path.write_text("5.0 -3.0\n0.0 20.0\n")
    np.testing.assert_array_equal(
        tsunami_module._read_grid_a(path),
        np.array([[10.0, -3.0], [0.0, 20.0]], dtype=np.float32),
    )


def test_read_grid_a_rejects_the_wrong_shape(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(tsunami_module, "IA", 2)
    monkeypatch.setattr(tsunami_module, "JA", 2)
    path = tmp_path / "grid_a.grd"
    path.write_text("5.0 -3.0 1.0\n")

    with pytest.raises(ValueError, match=r"Unexpected grid_a\.grd shape"):
        tsunami_module._read_grid_a(path)


_WINDOW = Window(ids=2, ide=3, jds=2, jde=3)
_UPLIFT = np.ones((2, 2), dtype=np.float32)


@pytest.fixture
def toy_model(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A 6x5 flat ocean, 1000 m deep, with two gauges."""
    monkeypatch.setattr(tsunami_module, "IA", 6)
    monkeypatch.setattr(tsunami_module, "JA", 5)
    monkeypatch.setattr(tsunami_module, "KD", 2)
    monkeypatch.setattr(tsunami_module, "NG", 2)
    model_dir = tmp_path / "model"
    (model_dir / "bathy").mkdir(parents=True)
    rows = [" ".join("1000.0" for _ in range(5)) for _ in range(6)]
    (model_dir / "bathy" / "grid_a.grd").write_text("\n".join(rows) + "\n")
    (model_dir / "tidal.dat").write_text("1 3 3\n2 4 4\n")
    return model_dir


def test_propagate_mini_end_to_end(
    toy_model: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(tsunami_module, "KE", 4)

    waves = tsunami_module.propagate(
        _WINDOW, _UPLIFT, toy_model, tmp_path / "checkpoint.npz"
    )

    np.testing.assert_array_equal(waves.minutes, [0.0, 0.1])
    np.testing.assert_array_equal(waves.gauges, [[1.0, 0.0], [0.837, 0.0]])
    assert waves.zmax.dtype == np.float32
    np.testing.assert_allclose(
        waves.zmax,
        np.array(
            [
                [0.0, 0.0, 0.0, 0.0, 0.0],
                [0.0, 0.007, 0.292, 0.003, 0.0],
                [0.0, 0.076, 1.0, 0.005, 0.0],
                [0.0, 0.003, 0.078, 0.0, 0.0],
                [0.0, 0.0, 0.001, 0.0, 0.0],
                [0.0, 0.0, 0.0, 0.0, 0.0],
            ],
            dtype=np.float32,
        ),
        atol=0.001,
    )
    # A cell has arrived at the first sample its sea moves 1 mm; the rest
    # never did.
    assert waves.arrival[2, 2] == 0.0
    assert waves.arrival[1, 2] == 6.0
    assert waves.arrival[1, 1] == 6.0
    # zmax is rounded to the millimetre, so [4, 2] shows 0.001 below it.
    arrived = np.zeros((6, 5), dtype=bool)
    arrived[1:4, 1:4] = True
    arrived[3, 3] = False
    np.testing.assert_array_equal(~np.isnan(waves.arrival), arrived)
    assert waves.frames.shape == (1, 1, 1)
    np.testing.assert_array_equal(waves.frame_seconds, [0.0])
    assert waves.wet.all()


def test_propagate_resumes_from_checkpoint_after_interruption(
    toy_model: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A crash after a checkpoint must resume with the same results as a fresh
    # run.
    monkeypatch.setattr(tsunami_module, "KE", 8)
    monkeypatch.setattr(tsunami_module, "_CHECKPOINT_INTERVAL", 2)

    reference = tsunami_module.propagate(
        _WINDOW, _UPLIFT, toy_model, tmp_path / "reference.npz"
    )

    real_mmnt = tsunami_module._mmnt
    call_count = 0

    def flaky_mmnt(*args: np.ndarray) -> None:
        nonlocal call_count
        call_count += 1
        if call_count == 4:
            raise RuntimeError("simulated worker crash")
        real_mmnt(*args)

    checkpoint = tmp_path / "resumed.npz"
    monkeypatch.setattr(tsunami_module, "_mmnt", flaky_mmnt)
    with pytest.raises(RuntimeError, match="simulated worker crash"):
        tsunami_module.propagate(_WINDOW, _UPLIFT, toy_model, checkpoint)
    assert tsunami_module._State.load(checkpoint) is not None

    monkeypatch.setattr(tsunami_module, "_mmnt", real_mmnt)
    resumed = tsunami_module.propagate(_WINDOW, _UPLIFT, toy_model, checkpoint)

    np.testing.assert_array_equal(resumed.zmax, reference.zmax)
    np.testing.assert_array_equal(resumed.minutes, reference.minutes)
    np.testing.assert_array_equal(resumed.gauges, reference.gauges)
    np.testing.assert_array_equal(resumed.arrival, reference.arrival)
    np.testing.assert_array_equal(resumed.frames, reference.frames)
    assert not checkpoint.exists()
    assert not (tmp_path / "reference.npz").exists()


def _state(
    k: int, shape: tuple[int, int] = (6, 5), rows: int = 0
) -> tsunami_module._State:
    def zeros() -> np.ndarray:
        return np.zeros(shape, dtype=np.float32)

    gauges = [np.zeros(2, dtype=np.float32) for _ in range(rows)]
    arrival = np.full(shape, np.nan, dtype=np.float32)
    frame = np.zeros(tsunami_module._frame_shape(), dtype=np.float32)
    frames = [frame] * -(-rows // tsunami_module.FRAME_EVERY)
    return tsunami_module._State(
        k,
        zeros(),
        zeros(),
        zeros(),
        zeros(),
        zeros(),
        zeros(),
        zeros(),
        gauges,
        arrival,
        frames,
    )


@pytest.mark.usefixtures("toy_model")
def test_checkpoint_round_trips(tmp_path: Path) -> None:
    path = tmp_path / "c.npz"
    _state(5, rows=3).save(path)

    loaded = tsunami_module._State.load(path)

    assert loaded is not None
    assert loaded.k == 5
    assert len(loaded.gauges) == 3


@pytest.mark.usefixtures("toy_model")
def test_checkpoint_from_another_solver_version_is_ignored(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "c.npz"
    current = tsunami_module._SOLVER_VERSION
    monkeypatch.setattr(tsunami_module, "_SOLVER_VERSION", current + 1)
    _state(5, rows=3).save(path)
    monkeypatch.setattr(tsunami_module, "_SOLVER_VERSION", current)

    assert tsunami_module._State.load(path) is None


@pytest.mark.usefixtures("toy_model")
@pytest.mark.parametrize(
    ("k", "shape", "rows"),
    [
        pytest.param(5, (3, 3), 3, id="array shape"),
        pytest.param(5, (6, 5), 1, id="gauge rows"),
        pytest.param(10**6, (6, 5), 0, id="step index"),
    ],
)
def test_checkpoint_that_does_not_fit_the_run_is_ignored(
    k: int, shape: tuple[int, int], rows: int, tmp_path: Path
) -> None:
    path = tmp_path / "c.npz"
    _state(k, shape, rows).save(path)

    assert tsunami_module._State.load(path) is None


def _without_zmax(path: Path) -> None:
    np.savez(path, version=np.int64(tsunami_module._SOLVER_VERSION), k=np.int64(5))


@pytest.mark.usefixtures("toy_model")
@pytest.mark.parametrize(
    "damage",
    [
        pytest.param(lambda p: p.write_bytes(b"not a checkpoint"), id="garbage"),
        pytest.param(lambda p: p.write_bytes(p.read_bytes()[:200]), id="truncated"),
        pytest.param(_without_zmax, id="missing array"),
    ],
)
def test_a_damaged_checkpoint_is_ignored(
    damage: Callable[[Path], object], tmp_path: Path
) -> None:
    path = tmp_path / "c.npz"
    _state(5, rows=3).save(path)
    damage(path)

    assert tsunami_module._State.load(path) is None


@pytest.mark.usefixtures("toy_model")
def test_checkpoint_with_the_wrong_gauge_count_is_ignored(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "c.npz"
    _state(5, rows=3).save(path)
    monkeypatch.setattr(tsunami_module, "NG", 3)

    assert tsunami_module._State.load(path) is None
