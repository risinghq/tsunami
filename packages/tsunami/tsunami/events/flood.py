"""Flood an event's coast with the nonlinear solver and score it on land.

The linear run of `tsunami.events` stops at a 1 arc-minute cell offshore, where
a harbour cell is a few metres deep and the wave is amplified past the record.
This run carries the wave over ETOPO 2022 at 15 arc-seconds with wetting and
drying, and scores it at the event's tide gauges and post-tsunami survey marks.

    python -m tsunami.events.flood pisco2007 --source jimenez \
        --bathymetry ETOPO_2022_v1_60s_N90W180_bed.nc \
        --etopo15 ETOPO_2022_v1_15s_N00W090_surface.nc \
                  ETOPO_2022_v1_15s_S15W090_surface.nc
"""

import argparse
import json
import math
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from pathlib import Path

import h5py
import numpy as np
from scipy.interpolate import RegularGridInterpolator

from tsunami.domain import Grid, read_elevation
from tsunami.events.catalogue import EVENTS, Event
from tsunami.events.run import SOURCES, observed, subfaults
from tsunami.flood import Flood
from tsunami.flood import Grid as Bed
from tsunami.initial import seafloor, surface
from tsunami.inundation.topography import mosaic
from tsunami.observations import (
    Kind,
    Mark,
    Reading,
    fetch,
    read_readings,
    read_survey,
    runups_url,
)
from tsunami.source.geo import Array

Box = tuple[float, float, float, float]

MANNING = 0.025
# A gauge reads the nearest cell at least this deep, so it stays wet in the
# trough of the wave.
GAUGE_DEPTH = 2.0
# A survey mark is scored on the land that flooded within this distance.
RADIUS = 2000.0
# Water thinner than this on a cell does not count as flooding it.
FILM = 0.05
SAMPLE = 10.0
EARTH = 6_371_000.0


@dataclass(frozen=True)
class Harbour:
    """A tide gauge's peak, NaN where there is no record."""

    name: str
    ncei: float
    record: float
    model: float
    minutes: float


@dataclass(frozen=True)
class Scored:
    """A survey mark and the model's water at it.

    on_land is false where no land flooded within RADIUS; the model is then
    the peak sea level at the nearest wet cell, distance metres away.
    """

    name: str
    lon: float
    lat: float
    observed: float
    model: float
    on_land: bool
    distance: float


@dataclass(frozen=True)
class Coastal:
    event: str
    source: str
    shape: tuple[int, int]
    harbours: list[Harbour]
    marks: list[Scored]


def flood(
    event: Event,
    source: str,
    bathymetry: Path,
    tiles: Sequence[Path],
    cache: Path,
) -> Coastal:
    """Run the source over the event's coast and score its gauges and marks."""
    if event.coast is None:
        raise ValueError(f"{event.name} has no coast to flood")
    box = event.coast.box
    faults = subfaults(event, source, cache)
    fine = mosaic([_tile(path, box) for path in tiles if _overlaps(path, box)], *box)
    west, east, south, north = box
    coarse = read_elevation(
        bathymetry, west - 0.5, east + 0.5, south - 0.5, north + 0.5
    )
    part, lift = seafloor(coarse, faults)
    sea = _onto(coarse, surface(coarse, faults), fine, 0.0)
    elevation = -fine.depth
    bed = elevation + _onto(part, lift, fine, 0.0)
    level = np.where(elevation < 0.0, sea, bed)
    grid = Bed(
        bed,
        fine.dlon,
        fine.dlat,
        float(fine.lon[0]),
        float(fine.lat[0]),
        spherical=True,
    )
    # On a 460 m cell a film under a centimetre is rounding, not flooding.
    run = Flood(grid, level, manning=MANNING, sides="open", dry=1e-5, wet=1e-2)

    readings = read_readings(fetch(runups_url(event.ncei), cache / "runups.json"))
    gauges = _gauges(readings, fine, run.depth, box)
    series: dict[str, list[float]] = {name: [] for name in gauges}
    times = []
    t = 0.0
    while t < event.coast.hours * 3600.0:
        t += SAMPLE
        run.run(t)
        times.append(t)
        for name, (_, cell) in gauges.items():
            series[name].append(float(run.level[cell] - level[cell]))

    harbours = []
    for name, (reading, _) in gauges.items():
        model = np.array(series[name])
        peak = int(model.argmax())
        harbours.append(
            Harbour(
                name=name,
                ncei=reading.height,
                record=_recorded(event, name, cache),
                model=float(model[peak]),
                minutes=times[peak] / 60.0,
            )
        )
    survey = read_survey(cache / "runups.json")
    marks = _score(survey, fine, bed, run.max_surface, box)
    return Coastal(event.name, source, bed.shape, harbours, marks)


def summary(marks: Sequence[Scored]) -> dict[str, float]:
    """The median ratio of model to survey, the share within 1.5 times, and
    the geometric mean ratio."""
    ratio = np.array([m.model / m.observed for m in marks if m.observed > 0])
    return {
        "marks": int(ratio.size),
        "median": float(np.median(ratio)),
        "within": float(np.mean((ratio > 1 / 1.5) & (ratio < 1.5))),
        "geometric": float(np.exp(np.log(ratio).mean())),
    }


def _tile(path: Path, box: tuple[float, float, float, float]) -> Grid:
    west, east, south, north = box
    lon, lat = _axes(path)
    return read_elevation(
        path,
        max(west, lon[0]),
        min(east, lon[-1]),
        max(south, lat[0]),
        min(north, lat[-1]),
    )


def _overlaps(path: Path, box: tuple[float, float, float, float]) -> bool:
    west, east, south, north = box
    lon, lat = _axes(path)
    return bool(lon[0] < east and lon[-1] > west and lat[0] < north and lat[-1] > south)


def _axes(path: Path) -> tuple[Array, Array]:
    with h5py.File(path, "r") as nc:
        return np.asarray(nc["lon"][:]), np.asarray(nc["lat"][:])


def _onto(source: Grid, values: Array, target: Grid, outside: float) -> Array:
    lat, lon = np.meshgrid(target.lat, target.lon, indexing="ij")
    pick = RegularGridInterpolator(
        (source.lat, source.lon), values, bounds_error=False, fill_value=outside
    )
    return pick((lat, lon))


def _gauges(
    readings: Sequence[Reading], fine: Grid, depth: Array, box: Box
) -> dict[str, tuple[Reading, tuple[int, int]]]:
    west, east, south, north = box
    sea = np.argwhere(depth > GAUGE_DEPTH)
    gauges: dict[str, tuple[Reading, tuple[int, int]]] = {}
    for reading in readings:
        if reading.kind != Kind.TIDE_GAUGE or reading.name in gauges:
            continue
        if not (west < reading.lon < east and south < reading.lat < north):
            continue
        here = np.array(
            [
                (reading.lat - fine.lat[0]) / fine.dlat,
                (reading.lon - fine.lon[0]) / fine.dlon,
            ]
        )
        row, col = sea[np.argmin(((sea - here) ** 2).sum(axis=1))]
        gauges[reading.name] = (reading, (int(row), int(col)))
    return gauges


def _recorded(event: Event, name: str, cache: Path) -> float:
    record = event.records.get(name)
    if record is None or event.coast is None:
        return math.nan
    wave = observed(event, record, cache)
    t = wave.seconds_since(event.origin)
    keep = (t > 0) & (t < event.coast.hours * 3600.0)
    return float(np.nanmax(wave.height[keep])) if keep.any() else math.nan


def _score(
    survey: Sequence[Mark], fine: Grid, bed: Array, top: Array, box: Box
) -> list[Scored]:
    west, east, south, north = box
    lat, lon = np.meshgrid(fine.lat, fine.lon, indexing="ij")
    wet = top - bed > FILM
    flooded = wet & (bed > 0.0)
    scored = []
    for mark in survey:
        if not (west < mark.lon < east and south < mark.lat < north):
            continue
        metres = EARTH * np.hypot(
            np.radians(lon - mark.lon) * math.cos(math.radians(mark.lat)),
            np.radians(lat - mark.lat),
        )
        near = flooded & (metres < RADIUS)
        if near.any():
            model, on_land, distance = float(top[near].max()), True, 0.0
        else:
            cell = np.unravel_index(
                np.where(wet, metres, np.inf).argmin(), metres.shape
            )
            model, on_land, distance = float(top[cell]), False, float(metres[cell])
        scored.append(
            Scored(mark.name, mark.lon, mark.lat, mark.height, model, on_land, distance)
        )
    return scored


def main(argv: list[str] | None = None) -> None:
    coastal = [name for name, event in EVENTS.items() if event.coast is not None]
    parser = argparse.ArgumentParser(prog="python -m tsunami.events.flood")
    parser.add_argument("event", choices=coastal)
    parser.add_argument("--source", choices=SOURCES, default="usgs")
    parser.add_argument("--bathymetry", type=Path, required=True, help="ETOPO 60s")
    parser.add_argument("--etopo15", type=Path, nargs="+", required=True)
    parser.add_argument("--cache", type=Path, default=Path("observations"))
    parser.add_argument("--out", type=Path, default=Path("results"))
    args = parser.parse_args(argv)

    result = flood(
        EVENTS[args.event],
        args.source,
        args.bathymetry,
        args.etopo15,
        args.cache / args.event,
    )
    args.out.mkdir(parents=True, exist_ok=True)
    report = {**asdict(result), "summary": summary(result.marks)}
    path = args.out / f"{args.event}-{args.source}-flood.json"
    path.write_text(json.dumps(report, indent=2) + "\n")
    for h in result.harbours:
        print(
            f"{h.name}: model {h.model:.2f} m at {h.minutes:.0f} min, "
            f"NCEI {h.ncei:.2f} m, record {h.record:.2f} m"
        )
    print(json.dumps(report["summary"]))


if __name__ == "__main__":
    main()
