"""Tsunami rows for a joint slip inversion in bodywave.

    python -m tsunami.events.joint pisco2007 --plane EVENT.toml --bathymetry ...

bodywave fits teleseismic P waves with slip on the cells of one plane, each
cell slipping in two directions 45 degrees either side of a mean rake. Uplift
is linear in the slip vector, so a gauge's record of a metre of slip at rake r
is cos r times the record at rake 0 plus sin r times the record at rake 90.
This writes those two records per cell at one tsunami gauge, with the detided
record on the same samples less its mean there, as a JSON file bodywave adds
to its system.
"""

import argparse
import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from tsunami.domain import read_elevation
from tsunami.events.catalogue import EVENTS, Event
from tsunami.events.run import LEAD, observed
from tsunami.gauges import Gauge, Placement, place
from tsunami.greens import greens
from tsunami.observations import fetch, read_readings, runups_url
from tsunami.source import read_plane
from tsunami.source.geo import Array

# A cell's wave has arrived once the gauge moves by this share of the largest
# cell's change.
ARRIVAL = 0.01


@dataclass(frozen=True)
class Rows:
    """One gauge's record and its Green's functions on one plane's cells.

    Times are seconds after the origin, `interval` apart. `rake0` and
    `rake90` have one row per cell, along strike fastest, of metres of sea
    surface per metre of slip.
    """

    record: str
    placement: Placement
    time: Array
    observed: Array
    rake0: Array
    rake90: Array
    strike_count: int
    dip_count: int

    def as_dict(self) -> dict[str, object]:
        p = self.placement
        return {
            "record": self.record,
            "gauge": {
                "name": p.gauge.name,
                "lon": p.lon,
                "lat": p.lat,
                "depth": p.depth,
            },
            "start": float(self.time[0]),
            "interval": float(self.time[1] - self.time[0]),
            "strike_count": self.strike_count,
            "dip_count": self.dip_count,
            "observed": self.observed.round(5).tolist(),
            "rake0": self.rake0.round(7).tolist(),
            "rake90": self.rake90.round(7).tolist(),
        }


def rows(
    event: Event,
    plane_file: Path,
    bathymetry: Path,
    cache: Path,
    *,
    step: float = 1 / 60,
    interval: float = 60.0,
    workers: int = 1,
) -> Rows:
    """Propagate a metre of slip on each cell and window it on the record.

    The window starts LEAD seconds before the first cell's wave reaches the
    gauge, which keeps the record's seismic waves out, and ends with the
    event's hours or the record.
    """
    if len(event.records) != 1:
        raise ValueError(f"{event.name} names {len(event.records)} records, not one")
    ((name, record),) = event.records.items()
    plane = read_plane(plane_file)
    grid = read_elevation(bathymetry, *event.domain, step=step)
    placement = place(_gauge(event, name, cache), grid)
    cells = plane.cells(0.0) + plane.cells(90.0)
    unit = greens(
        grid,
        cells,
        event.hours * 3600.0,
        [placement.gauge],
        interval=interval,
        workers=workers,
    )
    # The buoy's sensor moves with the sea floor at the origin, so it records
    # the sea from its level then. The uplift's distant tail lifts that level
    # before any wave.
    heights = unit.heights[:, 0, :].T
    heights = heights - heights[:, :1]
    wave = observed(event, record, cache)
    t = wave.seconds_since(event.origin)
    change = np.abs(heights)
    reached = change.max(axis=0) > ARRIVAL * change.max()
    start = max(0.0, float(unit.time[np.argmax(reached)]) - LEAD)
    keep = (unit.time >= start) & (unit.time <= t[-1])
    count = len(cells) // 2
    # The two-day tidal fit leaves centimetres of offset under the window,
    # which no slip can fit, while a passing wave averages close to zero.
    record_heights = np.interp(unit.time[keep], t, wave.height)
    return Rows(
        record=record,
        placement=placement,
        time=unit.time[keep],
        observed=record_heights - record_heights.mean(),
        rake0=heights[:count, keep],
        rake90=heights[count:, keep],
        strike_count=plane.strike_count,
        dip_count=plane.dip_count,
    )


def _gauge(event: Event, name: str, cache: Path) -> Gauge:
    readings = read_readings(fetch(runups_url(event.ncei), cache / "runups.json"))
    for reading in readings:
        if reading.name == name:
            return Gauge(name, reading.lon, reading.lat)
    raise ValueError(f"NCEI lists no gauge {name!r} for {event.name}")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m tsunami.events.joint")
    parser.add_argument("event", choices=sorted(EVENTS))
    parser.add_argument("--plane", type=Path, required=True, help="bodywave event")
    parser.add_argument("--bathymetry", type=Path, required=True)
    parser.add_argument("--cache", type=Path, default=Path("observations"))
    parser.add_argument("--step", type=float, default=1.0, help="arc-minutes")
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    result = rows(
        EVENTS[args.event],
        args.plane,
        args.bathymetry,
        args.cache / args.event,
        step=args.step / 60,
        workers=args.workers,
    )
    args.out.write_text(json.dumps(result.as_dict()) + "\n")
    peak = float(np.abs(result.observed).max())
    print(
        f"{len(result.rake0)} cells, {result.time.size} samples from "
        f"{result.time[0]:.0f} s, record peak {peak:.3f} m"
    )


if __name__ == "__main__":
    main()
