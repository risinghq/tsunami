"""Tsunami Green's functions: the gauge records of each subfault's unit slip.

The linear shallow-water equations, Okada's solution, the horizontal term and
the Kajiura filter are all linear in slip. A gauge's record of a source is
then the sum over its subfaults of slip times the record of a metre of slip on
that subfault alone. One run per subfault gives the matrix that a slip
inversion against tsunami records fits (Satake 1987), alone or jointly with
seismic waveforms. Rake and rupture time are held at each subfault's own.
"""

import dataclasses
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from tsunami.domain import Grid
from tsunami.gauges import Gauge, Placement
from tsunami.initial import surface
from tsunami.propagation import propagate
from tsunami.source import Subfault
from tsunami.source.geo import Array


@dataclass(frozen=True)
class Greens:
    """Gauge records per metre of slip.

    heights has shape (samples, gauges, subfaults), in metres of sea surface
    per metre of slip, sampled at time.
    """

    time: Array
    heights: Array
    placements: list[Placement]
    dt: float

    def synthetic(self, slip: Array) -> Array:
        """Return the gauge records, (samples, gauges), of a slip per subfault."""
        records: Array = self.heights @ slip
        return records


def greens(
    grid: Grid,
    faults: Sequence[Subfault],
    duration: float,
    gauges: Sequence[Gauge],
    *,
    interval: float = 60.0,
) -> Greens:
    """Propagate a metre of slip on each subfault and record it at the gauges.

    Every subfault's uplift is computed on the window around all of them, as
    `surface` does for the whole source, so the synthetic of a slip model
    equals a run of that model.
    """
    columns = []
    result = None
    for fault in faults:
        unit = dataclasses.replace(fault, slip=1.0)
        uplift = surface(grid, [unit], around=faults)
        result = propagate(grid, uplift, duration, gauges, interval=interval)
        columns.append(result.gauges)
    if result is None:
        raise ValueError("no subfaults")
    return Greens(
        time=result.time,
        heights=np.stack(columns, axis=-1),
        placements=result.placements,
        dt=result.dt,
    )


def fit_slip(greens: Greens, observed: Array, *, damping: float = 0.0) -> Array:
    """Return the non-negative slip per subfault that best fits the records.

    observed has shape (samples, gauges) on greens.time, NaN where a gauge
    recorded nothing. The fit minimises |G s - d|^2 + damping^2 |s|^2 with
    s >= 0; damping is in metres of sea surface per metre of slip and trades
    the misfit for smaller slip where the records cannot tell subfaults
    apart.
    """
    samples, count, faults = greens.heights.shape
    if observed.shape != (samples, count):
        raise ValueError(
            f"observed has shape {observed.shape}, expected {(samples, count)}"
        )
    data = observed.ravel()
    known = np.isfinite(data)
    matrix = greens.heights.reshape(samples * count, faults)[known]
    matrix = np.vstack([matrix, damping * np.eye(faults)])
    target = np.concatenate([data[known], np.zeros(faults)])
    return _nnls(matrix, target)


def _nnls(a: Array, b: Array) -> Array:
    # Lawson and Hanson (1974): move the variable with the steepest descent
    # into the free set, solve least squares on it, and step back to the
    # boundary whenever that solution turns a free variable negative.
    n = a.shape[1]
    tolerance = 10 * np.finfo(float).eps * np.abs(a).sum(axis=0).max() * max(a.shape)
    x = np.zeros(n)
    free = np.zeros(n, dtype=bool)
    for _ in range(3 * n):
        gradient = a.T @ (b - a @ x)
        if free.all() or gradient[~free].max() <= tolerance:
            break
        free[np.argmax(np.where(free, -np.inf, gradient))] = True
        while free.any():
            trial = np.zeros(n)
            trial[free] = np.linalg.lstsq(a[:, free], b, rcond=None)[0]
            if trial[free].min() > 0:
                x = trial
                break
            falling = free & (trial <= 0)
            step = np.min(x[falling] / (x[falling] - trial[falling]))
            x = x + step * (trial - x)
            free &= x > tolerance
            x[~free] = 0.0
    return x
