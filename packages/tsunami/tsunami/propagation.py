"""Linear shallow-water propagation on a spherical longitude-latitude grid.

The scheme is the staggered leapfrog of TUNAMI-F1, the spherical form of
TUNAMI-N1 (Imamura et al. 2006), that the DHN model also uses: elevation at cell centres, discharge on the faces
between them, each advanced from the other half a step apart. Discharge
through a face with land on either side stays zero, so the coast reflects.
The outer faces radiate a wave normal to them out of the domain.

`propagate` runs one source and keeps its maxima. `reciprocal` returns the
gauge records of many sources from one run per gauge. Both step through a
backend from `tsunami.kernels`.
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
import numpy.typing as npt

from tsunami.domain import Grid
from tsunami.gauges import Gauge, Placement, place
from tsunami.kernels import GRAVITY, Cells, Floats, Leapfrog, backend
from tsunami.source.geo import EARTH_RADIUS, Array

__all__ = ["GRAVITY", "Records", "Result", "propagate", "reciprocal"]


@dataclass(frozen=True)
class Result:
    """What a run records.

    time holds the seconds of each gauge sample. gauges holds the elevation
    in metres, one column per placement. zmax is the highest elevation each
    cell reached and arrival the first second its elevation passed the
    threshold, NaN where it never did. surface is the elevation at the end
    of the run. frames holds snapshots of the elevation, (frames, rows,
    cols), on every stride-th row and column from the first; frame_time
    holds their seconds. Both are empty unless the run asked for frames.
    """

    time: Array
    gauges: Array
    placements: list[Placement]
    zmax: Array
    arrival: Array
    surface: Array
    dt: float
    # float32: a long run keeps over a hundred frames of the whole domain.
    frames: npt.NDArray[np.float32]
    frame_time: Array


@dataclass(frozen=True)
class Records:
    """The gauge records of many sources, (samples, gauges, sources)."""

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
    frame_every: int = 0,
    frame_stride: int = 1,
) -> Result:
    """Propagate an instantaneous sea-surface uplift for duration seconds.

    Gauges are sampled every interval seconds, from time zero. The time step
    defaults to 0.9 of the stable one and shrinks so that a whole number of
    steps fills each interval. Wet cells shallower than min_depth are
    deepened to it: linear theory breaks down at the shore, and a floor
    keeps near-dry cells from ringing. `kernel` names the backend and
    `dtype` the precision it steps in. With frame_every above zero, every
    frame_every-th gauge sample also keeps a frame of the elevation on every
    frame_stride-th row and column.
    """
    if uplift.shape != grid.depth.shape:
        raise ValueError(
            f"uplift has shape {uplift.shape}, expected {grid.depth.shape}"
        )
    run = _Run(grid, duration, gauges, interval, dt, min_depth)
    stepper = backend(kernel)(
        run.leapfrog(dtype), uplift, track=True, threshold=threshold
    )
    rows = np.array([p.row for p in run.placements], dtype=np.intp)
    cols = np.array([p.col for p in run.placements], dtype=np.intp)
    series = np.empty((run.samples, rows.size))
    frame_rows = np.arange(0, grid.lat.size, frame_stride, dtype=np.intp)[:, None]
    frame_cols = np.arange(0, grid.lon.size, frame_stride, dtype=np.intp)[None, :]
    kept = range(0, run.samples, frame_every) if frame_every > 0 else range(0)
    frames = np.empty((len(kept), frame_rows.size, frame_cols.size), np.float32)
    for sample in range(run.samples):
        if sample:
            stepper.advance(run.substeps)
        series[sample] = stepper.sample(rows, cols)
        if sample in kept:
            frames[sample // frame_every] = stepper.sample(frame_rows, frame_cols)
    surface, zmax, arrival = stepper.fields()
    return Result(
        time=run.time,
        gauges=series,
        placements=run.placements,
        zmax=zmax,
        arrival=arrival,
        surface=surface,
        dt=run.dt,
        frames=frames,
        frame_time=run.time[list(kept)],
    )


def reciprocal(
    grid: Grid,
    rows: Cells,
    cols: Cells,
    uplifts: Floats,
    duration: float,
    gauges: Sequence[Gauge],
    *,
    interval: float = 60.0,
    min_depth: float = 10.0,
    kernel: str = "cpu",
    dtype: npt.DTypeLike = np.float64,
) -> Records:
    """Return the gauge records of many sources from one run per gauge.

    uplifts has shape (sources, cells), each source's elevation at the cells
    in rows and cols and zero elsewhere. Elevation a metre high over an area
    raises a distant gauge as much as the same volume at the gauge raises
    that area, and the leapfrog keeps this symmetry to rounding, its
    radiating edges included. So a source's record is its uplift summed over
    the field a unit of volume at the gauge spreads, each cell weighted by
    its area.
    """
    if uplifts.shape[1:] != rows.shape:
        raise ValueError(
            f"uplifts have shape {uplifts.shape}, expected (sources, {rows.size})"
        )
    run = _Run(grid, duration, gauges, interval, None, min_depth)
    leapfrog = run.leapfrog(dtype)
    # A cell's area, up to a factor every cell shares.
    area = np.cos(np.radians(grid.lat))
    records = np.empty((run.samples, len(run.placements), len(uplifts)))
    # In the uplifts' precision, or numpy copies them all to convert.
    fields = np.empty((min(_BATCH, run.samples), rows.size), dtype=uplifts.dtype)
    for gauge, placement in enumerate(run.placements):
        impulse = np.zeros_like(grid.depth)
        impulse[placement.row, placement.col] = 1 / area[placement.row]
        stepper = backend(kernel)(leapfrog, impulse, track=False, threshold=0.0)
        for start in range(0, run.samples, len(fields)):
            batch = fields[: min(len(fields), run.samples - start)]
            for i, field in enumerate(batch):
                if start + i:
                    stepper.advance(run.substeps)
                field[:] = stepper.sample(rows, cols) * area[rows]
            records[start : start + len(batch), gauge] = batch @ uplifts.T
    return Records(time=run.time, gauges=records, placements=run.placements, dt=run.dt)


# Samples whose fields one product weighs against every uplift. A batch reads
# the uplifts from memory once. A product per sample would read them for every
# sample and spend most of a zone's build doing so.
_BATCH = 64


class _Run:
    """The time step, gauge cells and sampling of a run."""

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
