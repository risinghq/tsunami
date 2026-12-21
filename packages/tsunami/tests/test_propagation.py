import math

import numpy as np
import pytest

from tsunami.domain import Grid
from tsunami.gauges import Gauge, Placement
from tsunami.propagation import GRAVITY, propagate, reciprocal
from tsunami.source.geo import EARTH_RADIUS, Array, offsets


def _ocean(west: float, east: float, south: float, north: float, step: float) -> Grid:
    lon = np.arange(west + step / 2, east, step)
    lat = np.arange(south + step / 2, north, step)
    return Grid(lon=lon, lat=lat, depth=np.full((lat.size, lon.size), 4000.0))


def _hump(grid: Grid, lon0: float, lat0: float, sigma: float) -> Array:
    lat2, lon2 = np.meshgrid(grid.lat, grid.lon, indexing="ij")
    east, north = offsets(lon2, lat2, lon0, lat0)
    return np.exp(-(east**2 + north**2) / (2 * sigma**2))


def _distance(placement: Placement, lon0: float, lat0: float) -> float:
    east, north = offsets(
        np.array([placement.lon]), np.array([placement.lat]), lon0, lat0
    )
    return math.hypot(float(east[0]), float(north[0]))


def test_the_crest_travels_east_and_north_at_the_shallow_water_speed() -> None:
    # At 40 S a degree of longitude is 0.77 of a degree of latitude. The
    # crest leads r / c by part of the hump's width, so the speed comes from
    # its travel between gauges 200 and 400 km out along each direction.
    grid = _ocean(-6.0, 6.0, -45.0, -35.0, 0.1)
    gauges = []
    for reach in (200e3, 400e3):
        east = math.degrees(reach / (EARTH_RADIUS * math.cos(math.radians(40.0))))
        north = math.degrees(reach / EARTH_RADIUS)
        gauges += [Gauge("east", east, -40.0), Gauge("north", 0.0, -40.0 + north)]

    result = propagate(
        grid, _hump(grid, 0.0, -40.0, 40e3), 2600.0, gauges, interval=5.0
    )

    peaks = result.time[np.argmax(result.gauges, axis=0)]
    out = [_distance(p, 0.0, -40.0) for p in result.placements]
    speed = math.sqrt(GRAVITY * 4000.0)
    for near, far in ((0, 2), (1, 3)):
        travel = (out[far] - out[near]) / (peaks[far] - peaks[near])
        assert abs(travel - speed) < 0.02 * speed


def test_the_open_edges_let_the_wave_leave() -> None:
    # The reference is the same source in a domain wide enough that nothing
    # returns within the run. A gauge 100 km inside the small domain's edge
    # sees what leaves it. The gauge sits on a cell centre of both
    # grids, so both record the same cell.
    small = _ocean(-3.0, 3.0, -3.0, 3.0, 0.1)
    large = _ocean(-7.0, 7.0, -7.0, 7.0, 0.1)
    gauge = [Gauge("edge", 2.05, 0.05)]

    near, far = (
        propagate(grid, _hump(grid, 0.0, 0.0, 40e3), 2700.0, gauge, interval=10.0)
        for grid in (small, large)
    )

    peak = np.abs(far.gauges).max()
    assert np.abs(near.gauges - far.gauges).max() < 0.1 * peak


@pytest.mark.filterwarnings("error::RuntimeWarning")
def test_a_closed_basin_keeps_its_displaced_volume() -> None:
    # NOAA's first basic benchmark (Synolakis et al. 2007, PMEL-135):
    # integrate the elevation, not the water column, over a basin walled by
    # land, and the volume after many reflections must stay within 5% of the
    # source's. The flux form conserves it to rounding.
    grid = _ocean(-2.0, 2.0, -32.0, -28.0, 0.1)
    depth = grid.depth.copy()
    depth[:, :12] = np.linspace(5.0, 4000.0, 12)  # a shelf under the floor
    depth[[0, -1], :] = depth[:, [0, -1]] = -100.0
    depth[18:22, 25:29] = -50.0  # an island
    basin = Grid(lon=grid.lon, lat=grid.lat, depth=depth)
    uplift = np.where(basin.wet, _hump(basin, 0.5, -30.5, 40e3), 0.0)
    area = np.cos(np.radians(basin.lat))[:, None]

    result = propagate(basin, uplift, 3 * 3600.0)

    start = float((uplift * area).sum())
    assert abs(float((result.surface * area).sum()) - start) < 1e-9 * start
    assert np.abs(result.surface).max() > 0.01


def _gaussian_on_flat_sea(r: float, t: Array, depth: float, sigma: float) -> Array:
    # The axisymmetric solution of the linear long-wave equation released
    # from rest: the Hankel transform of a Gaussian, sigma^2 exp(-k^2
    # sigma^2 / 2), carried at the speed c. J0 is its Bessel integral.
    c = math.sqrt(GRAVITY * depth)
    k = np.linspace(0.0, 10.0 / sigma, 4000)
    theta = np.linspace(0.0, math.pi, 1001)
    j0 = np.trapezoid(np.cos(np.outer(k * r, np.sin(theta))), theta, axis=1) / math.pi
    spectrum = sigma**2 * k * np.exp(-((k * sigma) ** 2) / 2) * j0
    wave: Array = np.trapezoid(spectrum * np.cos(c * np.outer(t, k)), k, axis=1)
    return wave


def test_halving_the_cell_converges_on_the_flat_sea_solution() -> None:
    # NOAA's second basic benchmark asks that halving the cell move the
    # result toward a limit. Here the limit is known. A 30 km hump on a
    # 4000 m sea at the equator, recorded 250 km away: the misfit over the
    # waveform falls with the cell. What remains at fine cells is the
    # scheme's half-step start, a phase error of dt / 2.
    misfits = []
    for step in (0.1, 0.05):
        grid = _ocean(-4.0, 4.0, -4.0, 4.0, step)
        gauge = Gauge("east", math.degrees(250e3 / EARTH_RADIUS), 0.0)
        result = propagate(
            grid, _hump(grid, 0.0, 0.0, 30e3), 1800.0, [gauge], interval=20.0
        )
        r = _distance(result.placements[0], 0.0, 0.0)
        exact = _gaussian_on_flat_sea(r, result.time, 4000.0, 30e3)
        misfit = np.abs(result.gauges[:, 0] - exact).max() / exact.max()
        misfits.append(misfit)

    coarse, fine = misfits
    assert fine < 0.5 * coarse
    assert fine < 0.02


def test_the_interior_matches_the_dhn_solver() -> None:
    # tsdhn's kernels run on any array shape but fix the grid's first
    # latitude, its 4-minute spacing and a 3 s step. Within 3 minutes the
    # wave stays clear of the edges, where the two radiate differently.
    from tsdhn.legacy import propagation as dhn

    step = 4 / 60
    lon = np.arange(160, dtype=np.float64) * step
    lat = float(dhn._BLATA) + np.arange(60, dtype=np.float64) * step
    lat2, lon2 = np.meshgrid(
        np.arange(60, dtype=np.float64), np.arange(160, dtype=np.float64), indexing="ij"
    )
    depth = 3000.0 + 20.0 * lon2
    depth[40:, 100:] = -10.0  # a land corner the wave reaches
    uplift = np.exp(-(((lon2 - 80) / 6.0) ** 2) - ((lat2 - 30) / 2.0) ** 2)
    uplift[depth <= 0] = 0.0
    grid = Grid(lon=lon, lat=lat, depth=depth)

    result = propagate(grid, uplift, 180.0, dt=3.0, interval=3.0)

    h = depth.T.astype(np.float32)
    rx, cj, xx, yy = dhn._prelim(*dhn._hmn(h))
    z1 = uplift.T.astype(np.float32)
    zmax = z1.copy()
    z2, m1, m2, n1, n2 = (np.zeros_like(h) for _ in range(5))
    # The DHN loop updates elevation before discharge, so its first step
    # leaves the uplift as it is: step k there is step k - 1 here.
    for _ in range(61):
        dhn._mass(z1, z2, m1, n1, h, rx, cj)
        dhn._mmnt(z2, m1, m2, n1, n2, h, xx, yy)
        np.maximum(zmax, z2, out=zmax)
        z1, z2, m1, m2, n1, n2 = z2, z1, m2, m1, n2, n1

    assert result.dt == 3.0
    np.testing.assert_allclose(result.zmax, zmax.T, atol=1e-3)


def test_one_run_per_gauge_records_what_each_source_records_alone() -> None:
    # A coast with a shelf and an hour's run, so the waves cross land faces
    # and leave through the edges. The gauges sit at different latitudes.
    grid = _ocean(-3.0, 3.0, -3.0, 3.0, 0.1)
    depth = grid.depth.copy()
    depth[:, :10] = -10.0
    depth[:, 10:20] = np.linspace(20.0, 4000.0, 10)
    coast = Grid(lon=grid.lon, lat=grid.lat + 40.0, depth=depth)
    uplifts = np.stack([_hump(coast, 1.0, 40.5, 30e3), _hump(coast, -1.5, 39.0, 20e3)])
    gauges = [Gauge("shelf", -1.75, 40.05), Gauge("open", 2.05, 37.95)]

    # Sampled every 30 s, so the records span more than one batch of fields.
    alone = [propagate(coast, u, 3600.0, gauges, interval=30.0).gauges for u in uplifts]
    rows, cols = np.nonzero(coast.wet)
    together = reciprocal(
        coast, rows, cols, uplifts[:, rows, cols], 3600.0, gauges, interval=30.0
    )

    peak = np.abs(alone).max()
    for source, series in enumerate(alone):
        np.testing.assert_allclose(
            together.gauges[..., source], series, atol=1e-12 * peak
        )


def test_a_step_past_the_stable_one_or_a_mismatched_uplift_is_refused() -> None:
    grid = _ocean(-1.0, 1.0, -1.0, 1.0, 0.1)
    flat = np.zeros_like(grid.depth)

    with pytest.raises(ValueError, match="exceeds the stable step"):
        propagate(grid, flat, 60.0, dt=60.0)
    with pytest.raises(ValueError, match="expected"):
        propagate(grid, flat[1:], 60.0)
    with pytest.raises(ValueError, match="expected"):
        reciprocal(grid, np.arange(2), np.arange(2), flat, 60.0, [])
