"""Assess tsunami hazard at the central Peru ports: python -m tsunami.hazard."""

import argparse
import json
from pathlib import Path

import numpy as np

from tsunami.domain import read_elevation
from tsunami.gauges import Gauge
from tsunami.greens import Greens, greens, write_greens
from tsunami.hazard.assess import assess, scenario_peaks
from tsunami.hazard.occurrence import simulate
from tsunami.hazard.report import as_dict, tables
from tsunami.hazard.zone import read_zone_greens, scenarios, zone
from tsunami.source import Subfault

PORTS = (
    Gauge("Chimbote", -78.60, -9.08),
    Gauge("Huacho", -77.62, -11.12),
    Gauge("Callao", -77.17, -12.07),
    Gauge("Chorrillos", -77.03, -12.18),
    Gauge("Pisco", -76.28, -13.80),
)

# West, east, south and north: the zone and the ports with two degrees of sea
# around the zone for its uplift.
DOMAIN = (-83.0, -72.5, -17.5, -7.0)

THRESHOLDS = np.array([0.3, 1.0, 2.0, 4.0, 8.0])


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m tsunami.hazard")
    parser.add_argument("--bathymetry", type=Path)
    parser.add_argument(
        "--greens",
        type=Path,
        required=True,
        help="the zone's Green's functions; computed and saved when missing",
    )
    parser.add_argument("--out", type=Path, default=Path("results"))
    parser.add_argument("--runs", type=int, default=1_000_000)
    parser.add_argument("--years", type=int, default=50)
    parser.add_argument("--realizations", type=int, default=100)
    parser.add_argument("--terms", type=int, default=20)
    parser.add_argument("--step", type=float, default=1.0, help="arc-minutes")
    parser.add_argument("--hours", type=float, default=3.0)
    parser.add_argument("--seed", type=int, default=2024)
    parser.add_argument("--workers", type=int, default=1)
    args = parser.parse_args(argv)
    if not args.greens.exists() and args.bathymetry is None:
        parser.error("--bathymetry is needed to compute missing Green's functions")

    faults = zone()
    try:
        unit = _unit(args, faults)
    except ValueError as error:
        parser.error(str(error))
    rng = np.random.default_rng(args.seed)
    every = scenarios()
    peaks = scenario_peaks(
        unit,
        faults,
        every,
        rng,
        realizations=args.realizations,
        terms=args.terms,
    )
    ruptures = simulate(rng, args.runs, args.years)
    hazard = assess(peaks, every, ruptures, args.runs, THRESHOLDS, rng)

    names = [p.gauge.name for p in unit.placements]
    report = as_dict(hazard, peaks, every, names, THRESHOLDS, args.years)
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "hazard.json").write_text(json.dumps(report, indent=2) + "\n")
    print(tables(report), flush=True)


def _unit(args: argparse.Namespace, faults: list[Subfault]) -> Greens:
    if args.greens.exists():
        return read_zone_greens(args.greens)
    grid = read_elevation(args.bathymetry, *DOMAIN, step=args.step / 60)
    unit = greens(grid, faults, args.hours * 3600.0, PORTS, workers=args.workers)
    args.greens.parent.mkdir(parents=True, exist_ok=True)
    write_greens(args.greens, unit)
    return unit


if __name__ == "__main__":
    main()
