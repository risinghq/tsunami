"""Set up and read a GeoClaw inundation run: python -m tsunami.inundation.

`setup` writes a run directory for the uniform-slip scenario of one
magnitude that the zone's Green's functions give the highest peak at a port.
`report` reads the run's fgmax output back and prints the flooding.
"""

import argparse
import dataclasses
import json
from collections.abc import Sequence
from pathlib import Path

import numpy as np

from tsunami.domain import Grid, read_elevation
from tsunami.greens import Greens, read_greens
from tsunami.hazard.__main__ import DOMAIN
from tsunami.hazard.zone import Scenario, scenarios, zone
from tsunami.initial import seafloor
from tsunami.inundation.fgmax import Maxima, flooding, read_fgmax
from tsunami.inundation.geotiff import read_geotiff
from tsunami.inundation.run import Box, Layout, Region, write_run
from tsunami.inundation.topography import merge, mosaic
from tsunami.source import Subfault
from tsunami.source.scaling import RIGIDITY
from tsunami.stochastic import karhunen_loeve

# Chorrillos, from the Morro Solar to La Chira: Davila's flooded coast.
CHORRILLOS = (-77.07, -76.95, -12.25, -12.13)

# Level ratios below ETOPO's 1' cells: 15", 3" and the DEM's 1".
RATIOS = (4, 5, 3)

# Degrees of 15" bathymetry around the box, where level 2 may refine.
# Outside it the run stays at 1': a near-field wave is tens of kilometres
# long, and refining the whole domain overflows GeoClaw's 10000 grids.
APPROACH = 1.25

# Degrees around the box where level 3 may refine. At 3" a wider bay
# holds millions of cells, all flagged while the near-field wave passes.
BAY = 0.3

# The fine topography reaches past the box by this share of its size, so
# the forced level never reads coarser topography at its edge.
PAD = 0.1

# The random slips a percentile picks from.
REALIZATIONS = 1000
SEED = 2024


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m tsunami.inundation")
    commands = parser.add_subparsers(dest="command", required=True)
    setup = commands.add_parser("setup", help="write a run directory")
    setup.add_argument("--etopo60", type=Path, required=True)
    setup.add_argument("--etopo15", type=Path, required=True)
    setup.add_argument("--dem", type=Path, nargs="+", required=True)
    setup.add_argument(
        "--terrain", type=Path, nargs="+", help="bare-earth tiles on the DEM's cells"
    )
    setup.add_argument("--greens", type=Path, required=True)
    setup.add_argument("--port", default="Chorrillos")
    setup.add_argument("--mw", type=float, required=True)
    setup.add_argument(
        "--percentile",
        type=float,
        help="take the random slip at this percentile of the port's peaks",
    )
    setup.add_argument("--box", type=float, nargs=4, default=CHORRILLOS)
    setup.add_argument("--hours", type=float, default=2.5)
    setup.add_argument("--start", type=float, default=600.0, help="seconds")
    setup.add_argument("--out", type=Path, required=True)
    report = commands.add_parser("report", help="print a finished run's flooding")
    report.add_argument("run", type=Path)
    report.add_argument("--box", type=float, nargs=4, help="measure only this part")
    args = parser.parse_args(argv)
    if args.command == "setup":
        _setup(args)
    else:
        _report(args.run, Box(*args.box) if args.box else None)


def worst(greens: Greens, port: str, mw: float) -> tuple[Scenario, float]:
    """Return the uniform-slip scenario of magnitude mw highest at the port."""
    names = [p.gauge.name for p in greens.placements]
    if port not in names:
        raise ValueError(f"the Green's functions hold no gauge {port}")
    records = greens.heights[:, names.index(port), :]
    best: tuple[Scenario, float] | None = None
    for scenario in scenarios():
        if scenario.size.mw != mw:
            continue
        peak = float(records[:, scenario.cells].sum(axis=1).max() * scenario.size.slip)
        if best is None or peak > best[1]:
            best = (scenario, peak)
    if best is None:
        raise ValueError(f"no scenario of Mw {mw}")
    return best


def rough(
    greens: Greens,
    port: str,
    scenario: Scenario,
    faults: Sequence[Subfault],
    percentile: float,
) -> tuple[list[Subfault], float]:
    """Return the scenario with random slip, and the peak it raises at the port.

    Of REALIZATIONS Karhunen-Loève slips with the uniform slip's moment, it is
    the one whose peak is nearest the percentile. The seed is fixed, so every
    percentile picks from the same slips.
    """
    size = scenario.size
    names = [p.gauge.name for p in greens.placements]
    records = greens.heights[:, names.index(port), scenario.cells]
    expansion = karhunen_loeve(faults, size.length, size.width)
    moment = RIGIDITY * size.length * size.width * size.slip
    rng = np.random.default_rng(SEED)
    slips = np.array([expansion.sample(rng, moment) for _ in range(REALIZATIONS)])
    peaks = (records @ slips.T).max(axis=0)
    at = np.abs(peaks - np.percentile(peaks, percentile)).argmin()
    chosen = [
        dataclasses.replace(f, slip=float(s))
        for f, s in zip(faults, slips[at], strict=True)
    ]
    return chosen, float(peaks[at])


def _setup(args: argparse.Namespace) -> None:
    greens = read_greens(args.greens)
    scenario, peak = worst(greens, args.port, args.mw)
    every = zone()
    faults = [
        dataclasses.replace(every[i], slip=scenario.size.slip) for i in scenario.cells
    ]
    if args.percentile is not None:
        faults, peak = rough(greens, args.port, scenario, faults, args.percentile)
    domain, box = Box(*DOMAIN), Box(*args.box)
    near = _grow(box, APPROACH)
    # A degree past the domain, so GeoClaw's coarsest topography covers it.
    coarse = read_elevation(args.etopo60, *dataclasses.astuple(_grow(domain, 1.0)))
    window, uplift = seafloor(coarse, faults)
    approach = read_elevation(args.etopo15, *dataclasses.astuple(near))
    fine = _fine(
        args.dem, args.terrain, _grow(box, PAD * (box.east - box.west)), approach
    )
    finest = len(RATIOS) + 1
    layout = Layout(
        domain=domain,
        step=1 / 60,
        ratios=RATIOS,
        regions=(
            Region(domain, 1, 1),
            Region(near, 1, 2),
            Region(_grow(box, BAY), 1, 3),
            Region(box, finest, finest, args.start),
        ),
        fgmax=box,
        fgmax_start=args.start,
        duration=args.hours * 3600,
    )
    write_run(
        args.out, layout, [coarse, approach, fine], (window.lon, window.lat, uplift)
    )
    print(
        json.dumps(
            {
                "mw": scenario.size.mw,
                "first": scenario.first,
                "row": scenario.row,
                "slip": scenario.size.slip,
                "largest_slip": round(max(f.slip for f in faults), 3),
                "peak": round(peak, 3),
                "run": str(args.out),
            }
        )
    )


def _fine(
    dem: Sequence[Path], terrain: Sequence[Path] | None, box: Box, sea: Grid
) -> Grid:
    def cut(tiles: Sequence[Path]) -> Grid:
        return mosaic([read_geotiff(path) for path in tiles], *dataclasses.astuple(box))

    return merge(cut(dem), sea, cut(terrain) if terrain else None)


def _grow(box: Box, by: float) -> Box:
    return Box(box.west - by, box.east + by, box.south - by, box.north + by)


def _report(run: Path, box: Box | None) -> None:
    saved = np.load(run / "uplift.npz")
    uplift = Grid(lon=saved["lon"], lat=saved["lat"], depth=saved["up"])
    maxima = read_fgmax(run / "fgmax0001.txt")
    if box is not None:
        maxima = _within(maxima, box)
    print(json.dumps(dataclasses.asdict(flooding(maxima, uplift)), indent=2))


def _within(maxima: Maxima, box: Box) -> Maxima:
    inside = (maxima.lon >= box.west) & (maxima.lon <= box.east)
    inside &= (maxima.lat >= box.south) & (maxima.lat <= box.north)
    return Maxima(
        lon=maxima.lon[inside],
        lat=maxima.lat[inside],
        bed=maxima.bed[inside],
        depth=maxima.depth[inside],
        arrival=maxima.arrival[inside],
    )


if __name__ == "__main__":
    main()
