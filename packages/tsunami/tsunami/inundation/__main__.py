"""Set up and read a GeoClaw inundation run: python -m tsunami.inundation.

`setup` writes a run directory for the uniform-slip scenario of one
magnitude that the zone's Green's functions give the highest peak at a port.
`report` reads the run's fgmax output back and prints the flooding. `flood`
runs the same scenario with our own solver and prints its flooding.
"""

import argparse
import dataclasses
import json
from collections.abc import Sequence
from pathlib import Path

import numpy as np

from tsunami.domain import Grid, read_elevation
from tsunami.flood import Feed, Flood, Side, cascade, open_sea
from tsunami.flood import Grid as Bed
from tsunami.greens import Greens
from tsunami.hazard.__main__ import DOMAIN
from tsunami.hazard.zone import Scenario, read_zone_greens, scenarios, zone
from tsunami.initial import seafloor, surface
from tsunami.inundation.fgmax import Maxima, flooding, read_fgmax
from tsunami.inundation.geotiff import read_geotiff
from tsunami.inundation.run import Box, Layout, Region, write_run
from tsunami.inundation.topography import bilinear, coastal, refine
from tsunami.source import Subfault
from tsunami.source.scaling import RIGIDITY
from tsunami.stochastic import karhunen_loeve

# Chorrillos, from the Morro Solar to La Chira: Davila's flooded coast.
CHORRILLOS = (-77.07, -76.95, -12.25, -12.13)

# Level ratios below ETOPO's 1' cells: 15", 3" and the DEM's 1".
STEP = 1 / 60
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

# Seconds between the samples one level passes to the next in `flood`.
SAMPLE = 5.0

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
    flood.add_argument("--manning", type=float, default=0.025)
    flood.add_argument(
        "--out", type=Path, help="also save the maxima here, for report to read"
    )
    report = commands.add_parser("report", help="print a finished run's flooding")
    report.add_argument("run", type=Path)
    report.add_argument("--box", type=float, nargs=4, help="measure only this part")
    args = parser.parse_args(argv)
    try:
        if args.command == "setup":
            _setup(args)
        elif args.command == "flood":
            _flood(args)
        else:
            _report(args.run, Box(*args.box) if args.box else None)
    except ValueError as error:
        parser.error(str(error))


def _scenario_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--etopo60", type=Path, required=True)
    parser.add_argument("--etopo15", type=Path, required=True)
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
    coarse = read_elevation(args.etopo60, *dataclasses.astuple(_grow(domain, 1.0)))
    window, uplift = seafloor(coarse, faults)
    approach = read_elevation(args.etopo15, *dataclasses.astuple(_grow(box, APPROACH)))
    fine = _fine(
        args.dem, args.terrain, _grow(box, PAD * (box.east - box.west)), approach
    )
    # GeoClaw averages the topography over each cell. A finest cell centred
    # between DEM pixels averages four of them and lowers every beach crest,
    # so the domain and the fgmax box move under a cell onto the pixels.
    cell = STEP / float(np.prod(RATIOS))
    domain, box = (_on_pixels(b, fine, cell) for b in (domain, box))
    near = _grow(box, APPROACH)
    finest = len(RATIOS) + 1
    layout = Layout(
        domain=domain,
        step=STEP,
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
    print(json.dumps({**_describe(scenario, faults, peak), "run": str(args.out)}))


def _flood(args: argparse.Namespace) -> None:
    """Run the scenario with our own solver on GeoClaw's levels, nested one way.

    Each level is a fixed grid over the region GeoClaw lets that level
    refine, and starts from the same sea surface. The outer one has open
    sides; each other is fed by the level around it.
    """
    scenario, faults, peak = _scenario(args)
    domain, box = Box(*DOMAIN), Box(*args.box)
    coarse = read_elevation(args.etopo60, *dataclasses.astuple(_grow(domain, 1.0)))
    window, lift = seafloor(coarse, faults)
    uplift = Grid(lon=window.lon, lat=window.lat, depth=lift)
    sea = Grid(lon=coarse.lon, lat=coarse.lat, depth=surface(coarse, faults))
    approach = read_elevation(args.etopo15, *dataclasses.astuple(_grow(box, APPROACH)))
    fine = _fine(
        args.dem, args.terrain, _grow(box, PAD * (box.east - box.west)), approach
    )
    levels = [
        read_elevation(args.etopo60, *dataclasses.astuple(domain)),
        approach,
        _refine(approach.dlon / RATIOS[1], _grow(box, BAY), approach, fine),
        fine,
    ]
    runs: list[Flood] = []
    feeds: list[Feed] = []
    for level in levels:
        elevation = -level.depth
        bed = elevation + bilinear(uplift, level.lon[None, :], level.lat[:, None])
        start = bilinear(sea, level.lon[None, :], level.lat[:, None])
        grid = Bed(
            bed,
            level.dlon,
            level.dlat,
            float(level.lon[0]),
            float(level.lat[0]),
            spherical=True,
        )
        if runs:
            feeds.append(Feed(runs[-1], grid))
        sides: Sequence[Side] = feeds[-1].sides() if feeds else ["open"] * 4
        runs.append(
            Flood(
                grid,
                np.where(open_sea(elevation), start, bed),
                manning=args.manning,
                sides=sides,
            )
        )
    cascade(runs, feeds, args.hours * 3600.0, SAMPLE)

    lat, lon = np.meshgrid(fine.lat, fine.lon, indexing="ij")
    inner = runs[-1]
    maxima = Maxima(
        lon=lon.ravel(),
        lat=lat.ravel(),
        bed=inner.grid.z.ravel(),
        depth=inner.max_depth.ravel(),
        arrival=np.full(lon.size, np.nan),
    )
    if args.out is not None:
        args.out.mkdir(parents=True, exist_ok=True)
        np.savez(args.out / "uplift.npz", lon=window.lon, lat=window.lat, up=lift)
        np.savez(
            args.out / MAXIMA,
            **dataclasses.asdict(maxima),
            surface=inner.max_surface.ravel(),
        )
    found = flooding(_within(maxima, box), uplift)
    print(
        json.dumps(
            {
                **_describe(scenario, faults, peak),
                "manning": args.manning,
                "flooding": dataclasses.asdict(found),
            },
            indent=2,
        )
    )


def _fine(
    dem: Sequence[Path], terrain: Sequence[Path] | None, box: Box, sea: Grid
) -> Grid:
    return coastal(
        [read_geotiff(path) for path in dem],
        sea,
        box.west,
        box.east,
        box.south,
        box.north,
        terrain=[read_geotiff(path) for path in terrain or ()],
    )


def _refine(step: float, box: Box, coarse: Grid, fine: Grid) -> Grid:
    return refine(step, box.west, box.east, box.south, box.north, coarse, fine)


def _on_pixels(box: Box, pixels: Grid, cell: float) -> Box:
    """The box moved by at most half a cell, so cells of `cell` degrees
    counted from its corner have their centres on the pixels' lattice."""

    def offset(edge: float, first: float) -> float:
        return float((first - edge) % cell - cell / 2)

    dx, dy = offset(box.west, pixels.lon[0]), offset(box.south, pixels.lat[0])
    return Box(box.west + dx, box.east + dx, box.south + dy, box.north + dy)


def _grow(box: Box, by: float) -> Box:
    return Box(box.west - by, box.east + by, box.south - by, box.north + by)


def _report(run: Path, box: Box | None) -> None:
    saved = np.load(run / "uplift.npz")
    uplift = Grid(lon=saved["lon"], lat=saved["lat"], depth=saved["up"])
    maxima = _read_maxima(run)
    if box is not None:
        maxima = _within(maxima, box)
    print(json.dumps(dataclasses.asdict(flooding(maxima, uplift)), indent=2))


def _read_maxima(run: Path) -> Maxima:
    """Our solver's saved maxima, or else GeoClaw's fgmax output."""
    if (run / MAXIMA).exists():
        saved = np.load(run / MAXIMA)
        return Maxima(**{f.name: saved[f.name] for f in dataclasses.fields(Maxima)})
    return read_fgmax(run / "fgmax0001.txt")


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
