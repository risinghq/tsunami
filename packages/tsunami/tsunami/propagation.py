"""Linear shallow-water propagation on a spherical longitude-latitude grid.

The scheme is the staggered leapfrog of TUNAMI-N1 (Imamura et al. 2006) that
the DHN model also uses: elevation at cell centres, discharge on the faces
between them, each advanced from the other half a step apart. Discharge
through a face with land on either side stays zero, so the coast reflects.
The outer faces radiate a wave normal to them out of the domain.
"""

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import cast

import numba
import numpy as np

from tsunami.domain import Grid
from tsunami.gauges import Gauge, Placement, place
from tsunami.source.geo import EARTH_RADIUS, Array

GRAVITY = 9.80665

# Numba lacks type stubs for prange; keep this alias typed for mypy.
prange = cast("Callable[[int, int], range]", numba.prange)


def _jit[F: Callable[..., None]](fn: F) -> F:
    return cast("F", numba.njit(cache=True, parallel=True)(fn))


@dataclass(frozen=True)
class Result:
    """What a run records.

    time holds the seconds of each gauge sample; gauges holds the elevation
    in metres, one column per placement. zmax is the highest elevation each
    cell reached and arrival the first second its elevation passed the
    threshold, NaN where it never did. surface is the elevation at the end
    of the run.
    """

    time: Array
    gauges: Array
    placements: list[Placement]
    zmax: Array
    arrival: Array
    surface: Array
    dt: float


def stable_step(grid: Grid, min_depth: float = 10.0) -> float:
    """Return the largest stable time step for the grid, in seconds."""
    depth = np.where(grid.wet, np.maximum(grid.depth, min_depth), 0.0)
    dx = EARTH_RADIUS * np.cos(np.radians(grid.lat)) * math.radians(grid.dlon)
    dy = EARTH_RADIUS * math.radians(grid.dlat)
    speed = np.sqrt(GRAVITY * depth.max(axis=1))
    sea = speed > 0
    limit = 1.0 / (speed[sea] * np.sqrt(1.0 / dx[sea] ** 2 + 1.0 / dy**2))
    return float(limit.min())


def propagate(
    grid: Grid,
    uplift: Array,
    duration: float,
    gauges: Sequence[Gauge] = (),
    *,
    interval: float = 60.0,
    dt: float | None = None,
    min_depth: float = 10.0,
    threshold: float = 0.01,
) -> Result:
    """Propagate an instantaneous sea-surface uplift for duration seconds.

    Gauges are sampled every interval seconds, from time zero. The time step
    defaults to 0.9 of the stable one and shrinks so that a whole number of
    steps fills each interval. Wet cells shallower than min_depth are
    deepened to it: linear theory breaks down at the shore, and a floor
    keeps near-dry cells from ringing.
    """
    if uplift.shape != grid.depth.shape:
        raise ValueError(
            f"uplift has shape {uplift.shape}, expected {grid.depth.shape}"
        )
    limit = stable_step(grid, min_depth)
    if dt is None:
        dt = 0.9 * limit
    elif dt > limit:
        raise ValueError(f"dt {dt} s exceeds the stable step {limit:.3f} s")
    substeps = math.ceil(interval / dt)
    dt = interval / substeps
    placements = [place(gauge, grid) for gauge in gauges]

    wet = grid.wet
    depth = np.where(wet, np.maximum(grid.depth, min_depth), 0.0)
    z = np.where(wet, uplift, 0.0)
    m = np.zeros((grid.lat.size, grid.lon.size + 1))
    n = np.zeros((grid.lat.size + 1, grid.lon.size))
    zmax = z.copy()
    arrival = np.where(np.abs(z) > threshold, 0.0, np.nan)
    mass, gx, gy, edge = _coefficients(grid, depth, dt)

    rows = np.array([p.row for p in placements], dtype=np.int64)
    cols = np.array([p.col for p in placements], dtype=np.int64)
    samples = math.floor(duration / interval) + 1
    series = np.empty((samples, len(placements)))
    series[0] = z[rows, cols]
    for sample in range(1, samples):
        for step in range(substeps):
            t = ((sample - 1) * substeps + step + 1) * dt
            _momentum(z, m, n, gx, gy, edge)
            _mass(z, m, n, *mass)
            _track(z, zmax, arrival, t, threshold)
        series[sample] = z[rows, cols]
    return Result(
        time=np.arange(samples, dtype=np.float64) * interval,
        gauges=series,
        placements=placements,
        zmax=zmax,
        arrival=arrival,
        surface=z,
        dt=dt,
    )


def _coefficients(
    grid: Grid, depth: Array, dt: float
) -> tuple[tuple[Array, Array, Array], Array, Array, Array]:
    phi = np.radians(grid.lat)
    dlam, dphi = math.radians(grid.dlon), math.radians(grid.dlat)
    cos_c = np.cos(phi)
    # Latitudes of the south face of each row and the north face of the last.
    cos_f = np.cos(np.append(phi - dphi / 2, phi[-1] + dphi / 2))
    ax = dt / (EARTH_RADIUS * cos_c * dlam)
    ay = dt / (EARTH_RADIUS * cos_c * dphi)

    # A face carries discharge only with water on both sides.
    gx = np.zeros((grid.lat.size, grid.lon.size + 1))
    both = (depth[:, 1:] > 0) & (depth[:, :-1] > 0)
    face = GRAVITY * 0.5 * (depth[:, 1:] + depth[:, :-1]) * ax[:, None]
    gx[:, 1:-1] = np.where(both, face, 0.0)
    gy = np.zeros((grid.lat.size + 1, grid.lon.size))
    both = (depth[1:] > 0) & (depth[:-1] > 0)
    face = GRAVITY * 0.5 * (depth[1:] + depth[:-1]) * dt / (EARTH_RADIUS * dphi)
    gy[1:-1] = np.where(both, face, 0.0)
    edge = np.sqrt(GRAVITY * depth)
    return (ax, ay, cos_f), gx, gy, edge


@_jit
def _momentum(z: Array, m: Array, n: Array, gx: Array, gy: Array, edge: Array) -> None:
    ny, nx = z.shape
    for j in prange(0, ny):
        for i in range(1, nx):
            m[j, i] -= gx[j, i] * (z[j, i] - z[j, i - 1])
        # Outward discharge of a wave leaving normal to the edge: c times z.
        m[j, 0] = -edge[j, 0] * z[j, 0]
        m[j, nx] = edge[j, nx - 1] * z[j, nx - 1]
    for j in prange(1, ny):
        for i in range(nx):
            n[j, i] -= gy[j, i] * (z[j, i] - z[j - 1, i])
    for i in prange(0, nx):
        n[0, i] = -edge[0, i] * z[0, i]
        n[ny, i] = edge[ny - 1, i] * z[ny - 1, i]


@_jit
def _mass(z: Array, m: Array, n: Array, ax: Array, ay: Array, cos_f: Array) -> None:
    ny, nx = z.shape
    for j in prange(0, ny):
        for i in range(nx):
            z[j, i] -= ax[j] * (m[j, i + 1] - m[j, i]) + ay[j] * (
                n[j + 1, i] * cos_f[j + 1] - n[j, i] * cos_f[j]
            )


@_jit
def _track(z: Array, zmax: Array, arrival: Array, t: float, threshold: float) -> None:
    ny, nx = z.shape
    for j in prange(0, ny):
        for i in range(nx):
            zmax[j, i] = max(zmax[j, i], z[j, i])
            if np.isnan(arrival[j, i]) and abs(z[j, i]) > threshold:
                arrival[j, i] = t
