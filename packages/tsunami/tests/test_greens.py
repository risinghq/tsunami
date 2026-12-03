import dataclasses
from pathlib import Path

import numpy as np
import pytest

from tsunami.domain import Grid
from tsunami.gauges import Gauge
from tsunami.greens import Greens, fit_slip, greens, read_greens, write_greens
from tsunami.initial import surface
from tsunami.propagation import propagate
from tsunami.source import Subfault

GRID = Grid(
    lon=np.arange(-3.9, 4.0, 0.2),
    lat=np.arange(-3.9, 4.0, 0.2),
    depth=np.full((40, 40), 4000.0),
)
# Three thrust patches stacked north-south, and gauges north-east and
# south-west of them, so each patch reaches each gauge at its own time.
FAULTS = [
    Subfault(0.0, lat, 20e3, 0.0, 15.0, 90.0, 50e3, 40e3, 0.0)
    for lat in (-0.6, 0.0, 0.6)
]
GAUGES = [Gauge("north-east", 2.0, 2.0), Gauge("south-west", -2.0, -1.0)]
DURATION = 2400.0
SLIP = np.array([2.0, 0.0, 5.0])


@pytest.fixture(scope="module")
def unit() -> Greens:
    # In float64, so a sum of records matches a run of the sum to rounding.
    return greens(GRID, FAULTS, DURATION, GAUGES, dtype=np.float64)


def test_the_synthetic_of_a_slip_model_equals_a_run_of_it(unit: Greens) -> None:
    model = [dataclasses.replace(f, slip=s) for f, s in zip(FAULTS, SLIP, strict=True)]
    run = propagate(GRID, surface(GRID, model), DURATION, GAUGES)

    assert unit.heights.shape == (run.time.size, len(GAUGES), len(FAULTS))
    np.testing.assert_array_equal(unit.time, run.time)
    peak = np.abs(run.gauges).max()
    assert peak > 0.01
    np.testing.assert_allclose(unit.synthetic(SLIP), run.gauges, atol=1e-9 * peak)
    single = greens(GRID, FAULTS, DURATION, GAUGES)
    np.testing.assert_allclose(single.synthetic(SLIP), run.gauges, atol=1e-5 * peak)


def test_workers_and_a_saved_copy_give_the_same_functions(
    unit: Greens, tmp_path: Path
) -> None:
    parallel = greens(GRID, FAULTS, DURATION, GAUGES, workers=2, dtype=np.float64)
    np.testing.assert_array_equal(parallel.heights, unit.heights)

    path = tmp_path / "unit.greens"
    write_greens(path, unit)
    saved = read_greens(path)

    np.testing.assert_array_equal(saved.time, unit.time)
    np.testing.assert_array_equal(saved.heights, unit.heights)
    assert saved.placements == unit.placements
    assert saved.dt == unit.dt


def test_the_fit_recovers_the_slip_from_noisy_records_with_a_gap(
    unit: Greens,
) -> None:
    records = unit.synthetic(SLIP)
    noise = np.random.default_rng(7).normal(
        0.0, 0.01 * np.abs(records).max(), records.shape
    )
    observed = records + noise
    # The south-west gauge recorded nothing for its first half.
    observed[: observed.shape[0] // 2, 1] = np.nan

    slip = fit_slip(unit, observed)

    np.testing.assert_allclose(slip, SLIP, atol=0.15)
    assert slip.min() >= 0.0
    damped = fit_slip(unit, observed, damping=10 * np.abs(unit.heights).max())
    assert np.linalg.norm(damped) < 0.5 * np.linalg.norm(slip)


def test_records_of_another_shape_are_refused(unit: Greens) -> None:
    with pytest.raises(ValueError, match="shape"):
        fit_slip(unit, np.zeros((unit.time.size, 3)))
