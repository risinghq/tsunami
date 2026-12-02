"""Time each stage of a run: python -m tsunami.bench.

A run turns a subfault into a sea-surface uplift (Okada's deformation, the
horizontal term, the Kajiura filter) and steps it with the leapfrog. This
times each stage on the hazard domain, the propagation for every precision,
batch size and thread count asked for, and prints the best of the repeats.
The default grid is a synthetic margin, so it runs without data; a
bathymetry file times the real one.
"""

import argparse
import dataclasses
import math
import time
from collections.abc import Callable
from pathlib import Path

import numba
import numpy as np

from tsunami.domain import Grid, read_elevation
from tsunami.gauges import Gauge
from tsunami.hazard.__main__ import DOMAIN
from tsunami.hazard.zone import zone
from tsunami.initial import window
from tsunami.propagation import propagate_many
from tsunami.source import deformation, horizontal_uplift, kajiura_filter
from tsunami.source.geo import Array

# The synthetic margin: the coast through Callao along the trench's strike,
# the sea floor falling seaward to an abyssal plain.
COAST = (-77.2, -12.1)
STRIKE = 323.0
SLOPE = 40.0  # metres of depth per kilometre offshore
ABYSS = 5000.0

# Offshore of Callao on both grids. A gauge costs a sample per interval, so
# one stands for any number.
GAUGES = [Gauge("offshore", -79.0, -12.5)]


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m tsunami.bench")
    parser.add_argument("--bathymetry", type=Path, help="ETOPO or GEBCO NetCDF")
    parser.add_argument("--step", type=float, default=1.0, help="arc-minutes")
    parser.add_argument("--minutes", type=float, default=30.0, help="simulated")
    parser.add_argument("--dtypes", default="float64,float32")
    parser.add_argument("--batches", default="1")
    parser.add_argument("--threads", default=f"1,{numba.get_num_threads()}")
    parser.add_argument("--repeat", type=int, default=3)
    args = parser.parse_args(argv)

    grid = (
        read_elevation(args.bathymetry, *DOMAIN, step=args.step / 60)
        if args.bathymetry
        else margin(args.step / 60)
    )
    print(f"grid {grid.depth.shape[0]} x {grid.depth.shape[1]}")
    uplift = _source(grid, args.repeat)
    everything = numba.get_num_threads()
    for dtype in args.dtypes.split(","):
        for batch in (int(b) for b in args.batches.split(",")):
            uplifts = np.repeat(uplift[None], batch, axis=0)
            for threads in (int(t) for t in args.threads.split(",")):
                numba.set_num_threads(threads)
                step = _step(grid, uplifts, args.minutes * 60.0, dtype, args.repeat)
                rate = grid.depth.size * batch / step / 1e6
                print(
                    f"propagate {dtype} batch {batch} threads {threads}: "
                    f"{step * 1e3:.3f} ms/step, "
                    f"{step / batch * 1e3:.3f} ms/step/source, {rate:.0f} Mcell/s"
                )
    numba.set_num_threads(everything)


def margin(step: float) -> Grid:
    """Return the hazard domain over the synthetic margin at step degrees."""
    west, east, south, north = DOMAIN
    lon = np.arange(west + step / 2, east, step)
    lat = np.arange(south + step / 2, north, step)
    lat2, lon2 = np.meshgrid(lat, lon, indexing="ij")
    east_km = (lon2 - COAST[0]) * 111.2 * np.cos(np.radians(lat2))
    north_km = (lat2 - COAST[1]) * 111.2
    # Distance off the coast line, positive to the left of the strike: the sea.
    strike = math.radians(STRIKE)
    offshore = north_km * math.sin(strike) - east_km * math.cos(strike)
    depth = np.clip(SLOPE * offshore, -500.0, ABYSS)
    return Grid(lon=lon, lat=lat, depth=depth)


def _source(grid: Grid, repeat: int) -> Array:
    # A metre of slip on the subfault at the middle of the hazard zone, on
    # the zone's window, as one Green's function run computes it.
    faults = zone()
    unit = dataclasses.replace(faults[len(faults) // 2], slip=1.0)
    rows, cols = window(grid, faults)
    lon, lat = grid.lon[cols], grid.lat[rows]
    depth = np.maximum(grid.depth[rows, cols], 0.0)
    seafloor = deformation([unit], lon, lat)
    lifted = horizontal_uplift(seafloor, depth, lon, lat)
    stages: list[tuple[str, Callable[[], object]]] = [
        ("okada", lambda: deformation([unit], lon, lat)),
        ("horizontal", lambda: horizontal_uplift(seafloor, depth, lon, lat)),
        ("kajiura", lambda: kajiura_filter(lifted, depth, lon, lat)),
    ]
    print(f"window {depth.shape[0]} x {depth.shape[1]}")
    for name, stage in stages:
        print(f"{name}: {_best(repeat, stage) * 1e3:.1f} ms")
    out = np.zeros_like(grid.depth)
    out[rows, cols] = kajiura_filter(lifted, depth, lon, lat)
    return out


def _step(
    grid: Grid, uplifts: Array, duration: float, dtype: str, repeat: int
) -> float:
    # Seconds per leapfrog step, after a short run that compiles the kernel.
    dt = propagate_many(grid, uplifts, 60.0, GAUGES, dtype=dtype).dt
    elapsed = _best(
        repeat, lambda: propagate_many(grid, uplifts, duration, GAUGES, dtype=dtype)
    )
    return elapsed / round(duration / dt)


def _best(repeat: int, run: Callable[[], object]) -> float:
    times = []
    for _ in range(repeat):
        start = time.perf_counter()
        run()
        times.append(time.perf_counter() - start)
    return min(times)


if __name__ == "__main__":
    main()
