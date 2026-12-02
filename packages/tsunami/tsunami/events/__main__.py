"""Run catalogued events: python -m tsunami.events pisco2007 --bathymetry ..."""

import argparse
import json
from pathlib import Path

from tsunami.events.catalogue import EVENTS
from tsunami.events.report import as_dict, table
from tsunami.events.run import SOURCES, run, sources


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m tsunami.events")
    parser.add_argument("events", nargs="*", help=f"any of {', '.join(EVENTS)}")
    parser.add_argument("--bathymetry", type=Path, required=True)
    parser.add_argument("--cache", type=Path, default=Path("observations"))
    parser.add_argument("--out", type=Path, default=Path("results"))
    parser.add_argument("--source", choices=SOURCES, action="append")
    parser.add_argument("--step", type=float, default=1.0, help="arc-minutes")
    args = parser.parse_args(argv)
    unknown = sorted(set(args.events) - set(EVENTS))
    if unknown:
        parser.error(f"unknown events: {', '.join(unknown)}")

    args.out.mkdir(parents=True, exist_ok=True)
    for name in args.events or EVENTS:
        event = EVENTS[name]
        available = sources(event)
        for source in [s for s in args.source or SOURCES if s in available]:
            outcome = run(
                event, source, args.bathymetry, args.cache / name, args.step / 60
            )
            report = args.out / f"{name}-{source}.json"
            report.write_text(json.dumps(as_dict(outcome), indent=2) + "\n")
            print(f"## {event.title}, {source}\n\n{table(outcome)}\n", flush=True)


if __name__ == "__main__":
    main()
