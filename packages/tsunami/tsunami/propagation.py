"""Linear shallow-water propagation on a spherical longitude-latitude grid.

The scheme is the staggered leapfrog of TUNAMI-N1 (Imamura et al. 2006) that
the DHN model also uses: elevation at cell centres, discharge on the faces
between them, each advanced from the other half a step apart. Discharge
through a face with land on either side stays zero, so the coast reflects.
The outer faces radiate a wave normal to them out of the domain.

`propagate` runs one source and keeps its maxima; `propagate_many` runs a
batch of sources on the same grid and keeps only their gauge records. Both
step through a backend from `tsunami.kernels`.
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
import numpy.typing as npt

from tsunami.domain import Grid
from tsunami.gauges import Gauge, Placement, place
from tsunami.kernels import GRAVITY, Backend, Leapfrog, backend
from tsunami.source.geo import EARTH_RADIUS, Array

__all__ = ["GRAVITY", "Records", "Result", "propagate", "propagate_many"]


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


@dataclass(frozen=True)
class Records:
    """The gauge records of a batch of sources, (samples, gauges, sources)."""

    time: Array
    gauges: Array
    placements: list[Placement]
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
    kernel: str = "cpu",
    dtype: npt.DTypeLike = np.float64,
) -> Result:
    """Propagate an instantaneous sea-surface uplift for duration seconds.

    Gauges are sampled every interval seconds, from time zero. The time step
    defaults to 0.9 of the stable one and shrinks so that a whole number of
    steps fills each interval. Wet cells shallower than min_depth are
    deepened to it: linear theory breaks down at the shore, and a floor
    keeps near-dry cells from ringing. `kernel` names the backend and
    `dtype` the precision it steps in.
    """
    if uplift.shape != grid.depth.shape:
        raise ValueError(
            f"uplift has shape {uplift.shape}, expected {grid.depth.shape}"
        )
    run = _Run(grid, duration, gauges, interval, dt, min_depth)
    stepper = backend(kernel)(
        run.leapfrog(dtype), uplift[None], track=True, threshold=threshold
    )
    series = run.record(stepper)
    surface, zmax, arrival = (field[0] for field in stepper.fields())
    return Result(
        time=run.time,
        gauges=series[..., 0],
        placements=run.placements,
        zmax=zmax,
        arrival=arrival,
        surface=surface,
        dt=run.dt,
    )


def propagate_many(
    grid: Grid,
    uplifts: Array,
    duration: float,
    gauges: Sequence[Gauge],
    *,
    interval: float = 60.0,
    dt: float | None = None,
    min_depth: float = 10.0,
    kernel: str = "cpu",
    dtype: npt.DTypeLike = np.float64,
) -> Records:
    """Propagate a batch of uplifts, shape (sources, lat, lon), together.

    Each source runs as `propagate` would run it alone, without its maxima.
    A batch shares one read of the coefficients per row, which pays only
    while the batch's state stays in cache; on a hazard grid one source per
    run is as fast per source (docs/performance.md).
    """
    if uplifts.shape[1:] != grid.depth.shape:
        raise ValueError(
            f"uplifts have shape {uplifts.shape}, "
            f"expected (sources, {grid.depth.shape[0]}, {grid.depth.shape[1]})"
        )
    run = _Run(grid, duration, gauges, interval, dt, min_depth)
    stepper = backend(kernel)(run.leapfrog(dtype), uplifts, track=False, threshold=0.0)
    return Records(
        time=run.time,
        gauges=run.record(stepper),
        placements=run.placements,
        dt=run.dt,
    )


class _Run:
    """The time step, gauge cells and sampling a run shares with a batch."""

    def __init__(
        self,
        grid: Grid,
        duration: float,
        gauges: Sequence[Gauge],
        interval: float,
        dt: float | None,
        min_depth: float,
    ) -> None:
        limit = stable_step(grid, min_depth)
        if dt is None:
            dt = 0.9 * limit
        elif dt > limit:
            raise ValueError(f"dt {dt} s exceeds the stable step {limit:.3f} s")
        self.substeps = math.ceil(interval / dt)
        self.dt = interval / self.substeps
        self.grid = grid
        self.min_depth = min_depth
        self.placements = [place(gauge, grid) for gauge in gauges]
        self.samples = math.floor(duration / interval) + 1
        self.time = np.arange(self.samples, dtype=np.float64) * interval

    def leapfrog(self, dtype: npt.DTypeLike) -> Leapfrog:
        return Leapfrog.of(self.grid, self.min_depth, self.dt, np.dtype(dtype))

    def record(self, stepper: Backend) -> Array:
        rows = np.array([p.row for p in self.placements], dtype=np.intp)
        cols = np.array([p.col for p in self.placements], dtype=np.intp)
        series = np.empty((self.samples, rows.size, stepper.sources))
        series[0] = stepper.sample(rows, cols)
        for sample in range(1, self.samples):
            stepper.advance(self.substeps)
            series[sample] = stepper.sample(rows, cols)
        return series
