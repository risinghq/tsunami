"""Run a catalogued event and compare its tsunami with what gauges recorded."""

import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from tsunami.domain import Grid, read_elevation
from tsunami.events.catalogue import Event
from tsunami.gauges import Gauge, Placement, place
from tsunami.initial import surface
from tsunami.observations import (
    Comparison,
    Reading,
    Series,
    compare,
    dart_url,
    detide,
    fetch,
    ioc_url,
    read_dart,
    read_ioc,
    read_readings,
    runups_url,
)
from tsunami.propagation import propagate
from tsunami.source import (
    Subfault,
    read_bodywave,
    read_corners,
    read_fsp,
    scaling_rectangle,
)
from tsunami.source.geo import Array

SOURCES = ("usgs", "rectangle", "bodywave", "jimenez")

# bodywave inversions shipped with the package, one folder per event holding
# the event file, its structure and the fort.37 report the run wrote.
BODYWAVE = Path(__file__).parent / "bodywave"

# Slip models published by Jimenez and coauthors, one table per event,
# transcribed from the paper each file cites.
JIMENEZ = Path(__file__).parent / "jimenez"

# Days of record on each side of the origin. Two days let the detiding fit
# separate the main diurnal and semidiurnal constituents.
RECORD_DAYS = 2

# Seconds before the model's first wave at which a comparison starts. A DART
# bottom-pressure record carries the earthquake's seismic waves for its first
# minutes, tens of centimetres of signal that is not tsunami. Every DART here
# sees the tsunami at least fifteen minutes after them.
LEAD = 600.0


@dataclass(frozen=True)
class Station:
    """One NCEI gauge reading, the model at its cell and the recorded waveform.

    Times are seconds after the origin and heights metres. `fit` is None
    where the catalogue names no waveform for the gauge, and otherwise
    starts LEAD seconds before the model's first wave.
    """

    name: str
    kind: str
    placement: Placement
    ncei_arrival: float
    ncei_height: float
    model_arrival: float
    model_height: float
    fit: Comparison | None


@dataclass(frozen=True)
class Outcome:
    """A run of one event from one source."""

    event: Event
    source: str
    subfaults: int
    dt: float
    stations: list[Station]
    skipped: list[str]


def run(
    event: Event,
    source: str,
    bathymetry: Path,
    cache: Path,
    step: float = 1 / 60,
    threshold: float = 0.01,
) -> Outcome:
    """Propagate the event's tsunami and compare it at every NCEI gauge.

    The finite-fault file, the NCEI readings and the records are fetched
    into cache once. Gauges more than three cells from the sea at this step
    are reported in `skipped`.
    """
    faults = subfaults(event, source, cache)
    grid = read_elevation(bathymetry, *event.domain, step=step)
    readings = read_readings(fetch(runups_url(event.ncei), cache / "runups.json"))
    placed, skipped = _place(readings, grid, event.domain)
    duration = event.hours * 3600.0
    result = propagate(
        grid,
        surface(grid, faults),
        duration,
        [p.gauge for _, p in placed],
        threshold=threshold,
    )
    stations = []
    for column, (reading, placement) in enumerate(placed):
        # A tide gauge stands on the coast and a DART on the sea floor, and
        # both move with it at the origin, so each records the sea from its
        # level then.
        model = result.gauges[:, column] - result.gauges[0, column]
        arrival = _first(result.time, model, threshold)
        record = event.records.get(reading.name)
        fit = None
        if record is not None:
            wave = observed(event, record, cache)
            t = wave.seconds_since(event.origin)
            start = 0.0 if math.isnan(arrival) else max(0.0, arrival - LEAD)
            end = min(duration, float(t[-1]))
            fit = compare(
                t, wave.height, result.time, model, start, end, threshold=threshold
            )
        stations.append(
            Station(
                name=reading.name,
                kind=reading.kind.name.lower(),
                placement=placement,
                ncei_arrival=_seconds(reading.arrival, event.origin),
                ncei_height=reading.height,
                model_arrival=arrival,
                model_height=float(model.max()),
                fit=fit,
            )
        )
    return Outcome(event, source, len(faults), result.dt, stations, skipped)


def sources(event: Event) -> tuple[str, ...]:
    """Return the sources the event can run from.

    The rectangle always can; the others only where the event has their model.
    """
    available = {
        "usgs": event.finite_fault is not None,
        "rectangle": True,
        "bodywave": (BODYWAVE / event.name / "fort.37").is_file(),
        "jimenez": (JIMENEZ / f"{event.name}.csv").is_file(),
    }
    return tuple(s for s in SOURCES if available[s])


def subfaults(event: Event, source: str, cache: Path) -> list[Subfault]:
    """Return the slip model the source names for the event."""
    if source == "usgs":
        if event.finite_fault is None:
            raise ValueError(f"{event.name} has no USGS finite fault")
        return read_fsp(fetch(event.finite_fault, cache / "finite_fault.fsp"))
    if source == "bodywave":
        folder = BODYWAVE / event.name
        return read_bodywave(folder / "event.toml", folder / "fort.37")
    if source == "jimenez":
        return read_corners(JIMENEZ / f"{event.name}.csv")
    if source == "rectangle":
        return [
            scaling_rectangle(
                event.mw,
                event.lon,
                event.lat,
                event.depth,
                event.strike,
                event.dip,
                event.rake,
                rigidity=event.rigidity,
            )
        ]
    raise ValueError(f"source {source!r} is none of {SOURCES}")


def observed(event: Event, record: str, cache: Path) -> Series:
    """Fetch a record around the origin and remove its tide.

    The event's hours after the origin stay out of the tidal fit.
    """
    start = event.origin - np.timedelta64(RECORD_DAYS, "D")
    end = event.origin + np.timedelta64(RECORD_DAYS, "D")
    network, code = record.split(":")
    if network == "dart":
        year = int(str(event.origin)[:4])
        path = fetch(dart_url(code, year), cache / f"{code}t{year}.txt.gz")
        series = read_dart(path)
    elif network == "ioc":
        series = read_ioc(fetch(ioc_url(code, start, end), cache / f"{code}.json"))
    else:
        raise ValueError(f"record {record!r} names no known network")
    wave_end = event.origin + np.timedelta64(int(event.hours * 3600), "s")
    return detide(series.window(start, end), exclude=(event.origin, wave_end))


def _place(
    readings: list[Reading], grid: Grid, domain: tuple[float, float, float, float]
) -> tuple[list[tuple[Reading, Placement]], list[str]]:
    west, east, south, north = domain
    placed, skipped, seen = [], [], set()
    for reading in readings:
        inside = west <= reading.lon <= east and south <= reading.lat <= north
        if not inside or reading.name in seen:
            continue
        seen.add(reading.name)
        try:
            placement = place(Gauge(reading.name, reading.lon, reading.lat), grid)
        except ValueError:
            skipped.append(reading.name)
            continue
        placed.append((reading, placement))
    return placed, skipped


def _seconds(instant: np.datetime64, origin: np.datetime64) -> float:
    if np.isnat(instant):
        return math.nan
    return float((instant - origin) / np.timedelta64(1, "s"))


def _first(time: Array, height: Array, threshold: float) -> float:
    above = np.flatnonzero(np.abs(height) > threshold)
    return float(time[above[0]]) if above.size else math.nan
