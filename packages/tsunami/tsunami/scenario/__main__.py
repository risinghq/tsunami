"""Run a forecast: python -m tsunami.scenario --mw 8.0 --lon -77 --lat -12 ..."""

import argparse
import json
from pathlib import Path

from tsunami.gauges import Gauge
from tsunami.scenario import Scenario, forecast, write


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m tsunami.scenario")
    parser.add_argument("--mw", type=float, required=True)
    parser.add_argument("--lon", type=float, required=True)
    parser.add_argument("--lat", type=float, required=True)
    parser.add_argument("--depth", type=float, required=True, help="km")
    parser.add_argument("--strike", type=float, required=True)
    parser.add_argument("--dip", type=float, required=True)
    parser.add_argument("--rake", type=float, default=90.0)
    parser.add_argument(
        "--stations",
        type=Path,
        required=True,
        help="JSON list of objects with name, lon and lat",
    )
    parser.add_argument("--bathymetry", type=Path, required=True)
    parser.add_argument("--hours", type=float, help="default: long enough")
    parser.add_argument("--out", type=Path, default=Path("forecast"))
    args = parser.parse_args(argv)

    scenario = Scenario(
        mw=args.mw,
        lon=args.lon,
        lat=args.lat,
        depth=args.depth * 1000.0,
        strike=args.strike,
        dip=args.dip,
        rake=args.rake,
    )
    stations = [
        Gauge(s["name"], float(s["lon"]), float(s["lat"]))
        for s in json.loads(args.stations.read_text())
    ]
    seconds = None if args.hours is None else args.hours * 3600.0
    result = forecast(scenario, stations, args.bathymetry, seconds=seconds)
    write(result, args.out)
    grid = result.grid
    print(
        f"{grid.lon.size} by {grid.lat.size} cells at {grid.dlon * 60:g}', "
        f"{result.time[-1] / 3600:.1f} h, {len(result.placements)} stations"
        + (f", skipped {', '.join(result.skipped)}" if result.skipped else "")
    )


if __name__ == "__main__":
    main()
