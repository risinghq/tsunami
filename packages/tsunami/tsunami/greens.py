"""Tsunami Green's functions: the gauge records of each subfault's unit slip.

The linear shallow-water equations, Okada's solution, the horizontal term and
the Kajiura filter are all linear in slip. A gauge's record of a source is
then the sum over its subfaults of slip times the record of a metre of slip on
that subfault alone. One run per subfault gives the matrix that a slip
inversion against tsunami records fits (Satake 1987), alone or jointly with
seismic waveforms. Rake and rupture time are held at each subfault's own.
"""

import dataclasses
import os
from collections.abc import Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from typing import Any

import numba
import numpy as np
import numpy.typing as npt

from tsunami.domain import Grid
from tsunami.gauges import Gauge, Placement
from tsunami.initial import surface
from tsunami.propagation import propagate_many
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
    workers: int = 1,
    dtype: npt.DTypeLike = np.float32,
) -> Greens:
    """Propagate a metre of slip on each subfault and record it at the gauges.

    Every subfault's uplift is computed on the window around all of them, as
    `surface` does for the whole source, so the synthetic of a slip model
    equals a run of that model. `workers` processes run subfaults at once,
    each stepping in `dtype`. float32 runs a step about twice as fast as
    float64; over three hours its records differ by about a millionth of
    their peak (docs/performance.md).
    """
    if not faults:
        raise ValueError("no subfaults")
    run = partial(
        _unit, grid, list(faults), duration, list(gauges), interval, np.dtype(dtype)
    )
    if workers > 1:
        # Each run is itself numba-parallel over all cores; split them, or
        # the workers' threads crowd the cores and each runs slower.
        threads = max(1, (os.cpu_count() or 1) // workers)
        with ProcessPoolExecutor(
            workers, initializer=numba.set_num_threads, initargs=(threads,)
        ) as pool:
            results = list(pool.map(run, range(len(faults))))
    else:
        results = [run(i) for i in range(len(faults))]
    return Greens(
        time=results[0].time,
        heights=np.stack([r.heights[..., 0] for r in results], axis=-1),
        placements=results[0].placements,
        dt=results[0].dt,
    )


def _unit(
    grid: Grid,
    faults: list[Subfault],
    duration: float,
    gauges: list[Gauge],
    interval: float,
    dtype: np.dtype[Any],
    index: int,
) -> Greens:
    unit = dataclasses.replace(faults[index], slip=1.0)
    uplift = surface(grid, [unit], around=faults)
    result = propagate_many(
        grid, uplift[None], duration, gauges, interval=interval, dtype=dtype
    )
    return Greens(
        time=result.time,
        heights=result.gauges,
        placements=result.placements,
        dt=result.dt,
    )


def write_greens(path: Path, greens: Greens) -> None:
    """Save Green's functions to an .npz file that `read_greens` reads back."""
    placements = greens.placements
    # Through a handle, so numpy keeps the path as given and adds no suffix.
    with path.open("wb") as file:
        np.savez(
            file,
            time=greens.time,
            heights=greens.heights,
            dt=greens.dt,
            names=np.array([p.gauge.name for p in placements]),
            gauges=np.array([(p.gauge.lon, p.gauge.lat) for p in placements]),
            cells=np.array([(p.row, p.col) for p in placements]),
            positions=np.array(
                [(p.lon, p.lat, p.depth, p.distance) for p in placements]
            ),
        )


def read_greens(path: Path) -> Greens:
    """Read Green's functions saved by `write_greens`."""
    with np.load(path) as data:
        placements = [
            Placement(
                gauge=Gauge(str(name), float(gauge[0]), float(gauge[1])),
                row=int(cell[0]),
                col=int(cell[1]),
                lon=float(position[0]),
                lat=float(position[1]),
                depth=float(position[2]),
                distance=float(position[3]),
            )
            for name, gauge, cell, position in zip(
                data["names"],
                data["gauges"],
                data["cells"],
                data["positions"],
                strict=True,
            )
        ]
        return Greens(
            time=data["time"],
            heights=data["heights"],
            placements=placements,
            dt=float(data["dt"]),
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
