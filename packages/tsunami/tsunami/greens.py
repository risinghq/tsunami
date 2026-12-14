"""Tsunami Green's functions: the gauge records of each subfault's unit slip.

The linear shallow-water equations, Okada's solution, the horizontal term and
the Kajiura filter are all linear in slip. A gauge's record of a source is
then the sum over its subfaults of slip times the record of a metre of slip on
that subfault alone. These records make the matrix that a slip inversion
against tsunami records fits (Satake 1987), alone or jointly with seismic
waveforms. Rake and rupture time are held at each subfault's own.
"""

import dataclasses
from collections.abc import Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from tsunami.domain import Grid
from tsunami.gauges import Gauge, Placement
from tsunami.initial import surface
from tsunami.kernels import Cells, Floats
from tsunami.propagation import reciprocal
from tsunami.source import Subfault
from tsunami.source.geo import Array


@dataclass(frozen=True)
class Greens:
    """Gauge records per metre of slip.

    heights has shape (samples, gauges, subfaults), in metres of sea surface
    per metre of slip, sampled at time. faults holds each subfault's lon, lat,
    depth and dip, so a reader can tell records of another geometry apart.
    """

    time: Array
    heights: Array
    placements: list[Placement]
    dt: float
    faults: Array | None = None

    def computed_for(self, faults: Sequence[Subfault]) -> bool:
        """Whether these records belong to exactly these subfaults' geometry."""
        if self.faults is None:
            return False
        theirs = geometry(faults)
        return self.faults.shape == theirs.shape and bool(
            np.allclose(self.faults, theirs, rtol=0.0, atol=1e-3)
        )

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
) -> Greens:
    """Return the record at each gauge of a metre of slip on each subfault.

    Each subfault's uplift is the term `surface` adds for it, so the
    synthetic of a slip model equals a run of that model. `workers` processes
    compute uplifts at once. The waves take one run per gauge, however many
    subfaults there are.
    """
    if not faults:
        raise ValueError("no subfaults")
    rows, cols = np.nonzero(grid.wet)
    # float32 holds an uplift to 1e-7 of itself and halves the largest array.
    uplifts = np.empty((len(faults), rows.size), dtype=np.float32)
    job = _Job(grid, list(faults), rows, cols)
    if workers > 1:
        # The job goes to each worker once, not with every subfault.
        with ProcessPoolExecutor(workers, initializer=_start, initargs=(job,)) as pool:
            chunk = max(1, len(faults) // (4 * workers))
            computed = pool.map(_worker_uplift, range(len(faults)), chunksize=chunk)
            for i, uplift in enumerate(computed):
                uplifts[i] = uplift
    else:
        for i in range(len(faults)):
            uplifts[i] = job.uplift(i)
    records = reciprocal(grid, rows, cols, uplifts, duration, gauges, interval=interval)
    return Greens(
        time=records.time,
        heights=records.gauges,
        placements=records.placements,
        dt=records.dt,
        faults=geometry(faults),
    )


def geometry(faults: Sequence[Subfault]) -> Array:
    """Return each subfault's lon, lat, depth and dip, the records' identity."""
    return np.array([(f.lon, f.lat, f.depth, f.dip) for f in faults], dtype=float)


@dataclass(frozen=True)
class _Job:
    """The uplifts of a build: each subfault's at the wet cells rows, cols."""

    grid: Grid
    faults: list[Subfault]
    rows: Cells
    cols: Cells

    def uplift(self, index: int) -> Floats:
        unit = dataclasses.replace(self.faults[index], slip=1.0)
        return surface(self.grid, [unit])[self.rows, self.cols].astype(np.float32)


# The job of a worker process, set once when the pool starts it.
_job: _Job | None = None


def _start(job: _Job) -> None:
    global _job
    _job = job


def _worker_uplift(index: int) -> Floats:
    if _job is None:
        raise RuntimeError("worker started without a job")
    return _job.uplift(index)


def write_greens(path: Path, greens: Greens) -> None:
    """Save Green's functions to an .npz file that `read_greens` reads back."""
    placements = greens.placements
    arrays: dict[str, Array] = {
        "time": greens.time,
        "heights": greens.heights,
        "dt": np.asarray(greens.dt),
        "names": np.array([p.gauge.name for p in placements]),
        "gauges": np.array([(p.gauge.lon, p.gauge.lat) for p in placements]),
        "cells": np.array([(p.row, p.col) for p in placements]),
        "positions": np.array(
            [(p.lon, p.lat, p.depth, p.distance) for p in placements]
        ),
    }
    if greens.faults is not None:
        arrays["faults"] = greens.faults
    # Through a handle, so numpy keeps the path as given and adds no suffix.
    with path.open("wb") as file:
        np.savez(file, allow_pickle=False, **arrays)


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
            faults=data.get("faults"),
        )


def fit_slip(greens: Greens, observed: Array, *, damping: float = 0.0) -> Array:
    """Return the non-negative slip per subfault that best fits the records.

    observed has shape (samples, gauges) on greens.time, NaN where a gauge
    recorded nothing. The fit minimises |G s - d|^2 + damping^2 |s|^2 with
    s >= 0. damping is in metres of sea surface per metre of slip and trades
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
