"""Set up and read a GeoClaw inundation run: python -m tsunami.inundation.

`setup` writes a run directory for the uniform-slip scenario of one
magnitude that the zone's Green's functions give the highest peak at a port.
`report` reads the run's fgmax output back and prints the flooding. `flood`
runs the same scenario with our own solver and prints its flooding. `coast`
prepares the one file a forecast needs to flood a coast.
"""

import argparse
import dataclasses
import json
from collections.abc import Sequence
from pathlib import Path

import numpy as np

from tsunami.domain import Grid
from tsunami.greens import Greens
from tsunami.hazard.__main__ import DOMAIN
from tsunami.hazard.zone import Scenario, read_zone_greens, scenarios, zone
from tsunami.initial import seafloor
from tsunami.inundation.box import Box
from tsunami.inundation.coast import SURFACE, Coast
from tsunami.inundation.fgmax import Maxima, flooding, read_fgmax
from tsunami.inundation.geotiff import read_geotiff
from tsunami.inundation.nested import (
    APPROACH,
    BAY,
    MANNING,
    RATIOS,
    STEP,
    Elevation,
    Inundation,
    inundate,
    read_approach,
    read_ground,
    shore,
)
from tsunami.inundation.run import Layout, Region, write_run
from tsunami.inundation.topography import TERRAIN_TOP
from tsunami.source import Subfault
from tsunami.source.scaling import RIGIDITY
from tsunami.stochastic import karhunen_loeve

# Chorrillos, from the Morro Solar to La Chira: Davila's flooded coast.
CHORRILLOS = (-77.07, -76.95, -12.25, -12.13)

# The random slips a percentile picks from.
REALIZATIONS = 1000
SEED = 2024

# Where flood --out saves our solver's maxima in a run directory.
MAXIMA = "maxima.npz"


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m tsunami.inundation")
    commands = parser.add_subparsers(dest="command", required=True)
    setup = commands.add_parser("setup", help="write a GeoClaw run directory")
    _scenario_arguments(setup)
    setup.add_argument("--start", type=float, default=600.0, help="seconds")
    setup.add_argument("--out", type=Path, required=True)
    flood = commands.add_parser(
        "flood", help="run the scenario with our own solver and print its flooding"
    )
    _scenario_arguments(flood)
    flood.add_argument("--manning", type=float, default=MANNING)
    flood.add_argument(
        "--out", type=Path, help="also save the maxima here, for report to read"
    )
    report = commands.add_parser("report", help="print a finished run's flooding")
    report.add_argument("run", type=Path)
    report.add_argument("--box", type=float, nargs=4, help="measure only this part")
    coast = commands.add_parser(
        "coast", help="write the prepared ground of one coast to a file"
    )
    coast.add_argument("--etopo15", type=Path, nargs="+", required=True)
    coast.add_argument("--dem", type=Path, nargs="+", required=True)
    coast.add_argument(
        "--terrain",
        nargs="+",
        action="append",
        default=[],
        metavar=("NAME", "TILE"),
        help="a bare-earth model and its tiles on the DEM's cells; repeatable",
    )
    coast.add_argument("--box", type=float, nargs=4, required=True)
    coast.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "setup":
            _setup(args)
        elif args.command == "flood":
            _flood(args)
        elif args.command == "coast":
            _coast(args)
        else:
            _report(args.run, Box(*args.box) if args.box else None)
    except ValueError as error:
        parser.error(str(error))


def _scenario_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--etopo60", type=Path, required=True)
    parser.add_argument("--etopo15", type=Path, nargs="+", required=True)
    parser.add_argument("--dem", type=Path, nargs="+", required=True)
    parser.add_argument(
        "--terrain", type=Path, nargs="+", help="bare-earth tiles on the DEM's cells"
    )
    parser.add_argument("--greens", type=Path, required=True)
    parser.add_argument("--port", default="Chorrillos")
    parser.add_argument("--mw", type=float, required=True)
    parser.add_argument(
        "--percentile",
        type=float,
        help="take the random slip at this percentile of the port's peaks",
    )
    parser.add_argument("--box", type=float, nargs=4, default=CHORRILLOS)
    parser.add_argument("--hours", type=float, default=2.5)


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


def _scenario(args: argparse.Namespace) -> tuple[Scenario, list[Subfault], float]:
    greens = read_zone_greens(args.greens)
    scenario, peak = worst(greens, args.port, args.mw)
    every = zone()
    faults = [
        dataclasses.replace(every[i], slip=scenario.size.slip) for i in scenario.cells
    ]
    if args.percentile is not None:
        faults, peak = rough(greens, args.port, scenario, faults, args.percentile)
    return scenario, faults, peak


def _elevation(args: argparse.Namespace) -> Elevation:
    return Elevation(
        coarse=args.etopo60,
        approach=args.etopo15,
        dem=[read_geotiff(path) for path in args.dem],
        terrain=[read_geotiff(path) for path in args.terrain or ()],
    )


def _describe(
    scenario: Scenario, faults: Sequence[Subfault], peak: float
) -> dict[str, object]:
    return {
        "mw": scenario.size.mw,
        "first": scenario.first,
        "row": scenario.row,
        "slip": scenario.size.slip,
        "largest_slip": round(max(f.slip for f in faults), 3),
        "peak": round(peak, 3),
    }


def _setup(args: argparse.Namespace) -> None:
    scenario, faults, peak = _scenario(args)
    domain, box = Box(*DOMAIN), Box(*args.box)
    # A degree past the domain, so GeoClaw's coarsest topography covers it.
    read = read_ground(_elevation(args), domain.grow(1.0), box)
    window, uplift = seafloor(read.coarse, faults)
    # GeoClaw averages the topography over each cell. A finest cell centred
    # between DEM pixels averages four of them and lowers every beach crest,
    # so the domain and the fgmax box move under a cell onto the pixels.
    cell = STEP / float(np.prod(RATIOS))
    domain, box = (_on_pixels(b, read.fine, cell) for b in (domain, box))
    finest = len(RATIOS) + 1
    layout = Layout(
        domain=domain,
        step=STEP,
        ratios=RATIOS,
        regions=(
            Region(domain, 1, 1),
            Region(box.grow(APPROACH), 1, 2),
            Region(box.grow(BAY), 1, 3),
            Region(box, finest, finest, args.start),
        ),
        fgmax=box,
        fgmax_start=args.start,
        duration=args.hours * 3600,
    )
    write_run(
        args.out,
        layout,
        [read.coarse, read.approach, read.fine],
        (window.lon, window.lat, uplift),
    )
    print(json.dumps({**_describe(scenario, faults, peak), "run": str(args.out)}))


def _flood(args: argparse.Namespace) -> None:
    scenario, faults, peak = _scenario(args)
    box = Box(*args.box)
    run = inundate(
        faults,
        read_ground(_elevation(args), Box(*DOMAIN), box),
        box,
        args.hours * 3600.0,
        manning=args.manning,
    )
    if args.out is not None:
        _save(args.out, run)
    print(
        json.dumps(
            {
                **_describe(scenario, faults, peak),
                "manning": args.manning,
                "flooding": dataclasses.asdict(run.flooding()),
            },
            indent=2,
        )
    )


def _coast(args: argparse.Namespace) -> None:
    box = Box(*args.box)
    approach = read_approach(args.etopo15, box)
    dem = [read_geotiff(path) for path in args.dem]
    surface = shore(dem, approach, box)
    ground = {SURFACE: surface}
    for name, *paths in args.terrain:
        tiles = [read_geotiff(Path(path)) for path in paths]
        ground[name] = shore(dem, approach, box, tiles)
    Coast(box, approach, ground).write(args.out)
    # How much of the low ground each model changes: a model with gaps, or
    # the wrong tiles, shows here.
    low = (surface.depth < 0) & (surface.depth > -TERRAIN_TOP)
    changed = {
        name: round(float((grid.depth != surface.depth)[low].mean()), 3)
        for name, grid in ground.items()
        if name != SURFACE and low.any()
    }
    print(
        json.dumps(
            {
                "cells": surface.depth.shape,
                "models": list(ground),
                "changed": changed,
                "bytes": args.out.stat().st_size,
            }
        )
    )


def _save(out: Path, run: Inundation) -> None:
    out.mkdir(parents=True, exist_ok=True)
    uplift = run.quake.uplift
    np.savez(out / "uplift.npz", lon=uplift.lon, lat=uplift.lat, up=uplift.depth)
    maxima = dataclasses.asdict(run.maxima())
    np.savez(out / MAXIMA, **maxima, surface=run.level.ravel())


def _on_pixels(box: Box, pixels: Grid, cell: float) -> Box:
    """The box moved by at most half a cell, so cells of `cell` degrees
    counted from its corner have their centres on the pixels' lattice."""

    def offset(edge: float, first: float) -> float:
        return float((first - edge) % cell - cell / 2)

    dx, dy = offset(box.west, pixels.lon[0]), offset(box.south, pixels.lat[0])
    return Box(box.west + dx, box.east + dx, box.south + dy, box.north + dy)


def _report(run: Path, box: Box | None) -> None:
    saved = np.load(run / "uplift.npz")
    uplift = Grid(lon=saved["lon"], lat=saved["lat"], depth=saved["up"])
    maxima = _read_maxima(run)
    if box is not None:
        maxima = maxima.within(box)
    print(json.dumps(dataclasses.asdict(flooding(maxima, uplift)), indent=2))


def _read_maxima(run: Path) -> Maxima:
    """Our solver's saved maxima, or else GeoClaw's fgmax output."""
    if (run / MAXIMA).exists():
        saved = np.load(run / MAXIMA)
        return Maxima(**{f.name: saved[f.name] for f in dataclasses.fields(Maxima)})
    return read_fgmax(run / "fgmax0001.txt")


if __name__ == "__main__":
    main()
