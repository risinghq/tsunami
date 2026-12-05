"""A forecast from an epicentre: the scaling rectangle run to coastal stations.

An early-warning form gives a magnitude, a depth and an epicentre. The source
is the uniform-slip rectangle of that magnitude (`scaling_rectangle`) on the
plane the caller gives, and the run covers the source and every station.
What it returns is data for a map and a chart, not a picture: the maximum
height and the arrival time on the grid, and the sea level at each station.
"""

import json
import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from tsunami.domain import Grid, read_elevation, spacing
from tsunami.gauges import Gauge, Placement, place
from tsunami.initial import surface
from tsunami.propagation import GRAVITY, propagate
from tsunami.source import scaling_rectangle
from tsunami.source.geo import EARTH_RADIUS, Array

__all__ = [
    "Forecast",
    "Scenario",
    "Window",
    "duration",
    "forecast",
    "window",
    "write",
]

# Steps the domain may take, as multiples of the bathymetry file's own step.
# The finest one whose grid fits the cell budget wins.
FACTORS = (1, 2, 3, 4, 5, 6, 8, 10)

# Cells a forecast may use. A 1' grid of 2.5 million cells covers the Peruvian
# margin with room to spare, and a 4' one covers Japan to Peru. Either runs a
# day of propagation in minutes on one core.
CELLS = 2_500_000

# Degrees of sea kept around the source and the stations, so the waves
# reflected by the coasts just outside them stay in the run.
MARGIN = 5.0

# Depth in metres at which the first wave's speed is taken to bound its travel
# time: the Pacific's mean depth is about 4 km, where long waves run at
# sqrt(g h) = 198 m/s.
OCEAN_DEPTH = 4000.0

# Seconds the run continues after the first wave could reach the farthest
# station. The largest wave on the Peruvian coast often comes one to three
# hours after the first, as shelf and edge waves (Ioualalen et al. 2013).
AFTER = 3 * 3600.0

# A quantised grid keeps this value where there is land or no wave.
NODATA = 65535


@dataclass(frozen=True)
class Scenario:
    """An earthquake as a warning form gives it, in degrees and metres."""

    mw: float
    lon: float
    lat: float
    depth: float
    strike: float
    dip: float
    rake: float = 90.0


@dataclass(frozen=True)
class Window:
    """The domain of a forecast: its bounds in degrees and its step.

    It runs eastward from west to east, so west may exceed east when it crosses
    the antimeridian.
    """

    west: float
    east: float
    south: float
    north: float
    step: float


@dataclass(frozen=True)
class Forecast:
    """The maximum height and arrival time on the grid and the station records.

    zmax is in metres and arrival in seconds after the origin, both NaN on land
    and arrival also where no wave passed the threshold. records holds one
    column per placement, the sea level relative to its level at the origin.
    A wave arrives where the sea first moves threshold metres.
    """

    scenario: Scenario
    grid: Grid
    zmax: Array
    arrival: Array
    time: Array
    records: Array
    placements: list[Placement]
    skipped: list[str]
    threshold: float

    def arrivals(self) -> list[float | None]:
        """Return the seconds after the origin of each station's arrival.

        A station the wave never reaches has None.
        """
        moved = np.abs(self.records) >= self.threshold
        return [
            float(self.time[np.argmax(column)]) if column.any() else None
            for column in moved.T
        ]


def window(
    scenario: Scenario, stations: list[Gauge], native: float, cells: int = CELLS
) -> Window:
    """Return the domain around the source and the stations.

    Longitudes are unwrapped around the source's, so the box takes the short
    way across the antimeridian. The step is the finest multiple in FACTORS of
    the bathymetry's `native` step whose grid holds at most `cells` cells.
    """
    lons = [scenario.lon] + [
        scenario.lon + (s.lon - scenario.lon + 180.0) % 360.0 - 180.0 for s in stations
    ]
    lats = [scenario.lat] + [s.lat for s in stations]
    west, east = min(lons) - MARGIN, max(lons) + MARGIN
    south = max(min(lats) - MARGIN, -80.0)
    north = min(max(lats) + MARGIN, 80.0)
    for factor in FACTORS:
        step = factor * native
        if (east - west) * (north - south) / step**2 <= cells:
            return Window(west, east, south, north, step)
    raise ValueError(f"the domain needs more than {cells} cells at every step")


def duration(scenario: Scenario, stations: list[Gauge]) -> float:
    """Return seconds enough for the first wave to reach every station, and more.

    The farthest station's great-circle distance at the ocean's long-wave speed
    bounds the first wave's arrival. AFTER adds the hours of the largest waves.
    """
    speed = math.sqrt(GRAVITY * OCEAN_DEPTH)
    lat0 = math.radians(scenario.lat)
    farthest = 0.0
    for s in stations:
        lat = math.radians(s.lat)
        dlon = math.radians(s.lon - scenario.lon)
        cos_angle = math.sin(lat0) * math.sin(lat) + math.cos(lat0) * math.cos(
            lat
        ) * math.cos(dlon)
        farthest = max(farthest, math.acos(min(1.0, max(-1.0, cos_angle))))
    return EARTH_RADIUS * farthest / speed + AFTER


def forecast(
    scenario: Scenario,
    stations: list[Gauge],
    bathymetry: Path,
    *,
    seconds: float | None = None,
    cells: int = CELLS,
    threshold: float = 0.01,
) -> Forecast:
    """Run the scenario's rectangle on a cut of the bathymetry.

    Stations more than three cells from the sea at the chosen step are
    reported in `skipped`. Without `seconds`, the run lasts `duration`.
    """
    box = window(scenario, stations, spacing(bathymetry), cells)
    grid = read_elevation(
        bathymetry, box.west, box.east, box.south, box.north, step=box.step
    )
    fault = scaling_rectangle(
        scenario.mw,
        scenario.lon,
        scenario.lat,
        scenario.depth,
        scenario.strike,
        scenario.dip,
        scenario.rake,
    )
    placed, skipped = [], []
    for station in stations:
        try:
            place(station, grid)
        except ValueError:
            skipped.append(station.name)
        else:
            placed.append(station)
    result = propagate(
        grid,
        surface(grid, [fault]),
        duration(scenario, stations) if seconds is None else seconds,
        placed,
        threshold=threshold,
        dtype=np.float32,
    )
    wet = grid.wet
    return Forecast(
        scenario=scenario,
        grid=grid,
        zmax=np.where(wet, result.zmax, np.nan),
        arrival=np.where(wet, result.arrival, np.nan),
        time=result.time,
        # A tide gauge moves with the coast at the origin, so it records the
        # sea from its level then.
        records=result.gauges - result.gauges[0],
        placements=result.placements,
        skipped=skipped,
        threshold=threshold,
    )


def write(result: Forecast, folder: Path) -> None:
    """Write zmax and arrival as quantised grids, and the stations as JSON.

    Each grid is `NAME.u16`, little-endian unsigned 16-bit values in rows from
    north to south, with `NAME.json` beside it: the bounds of the cell centres,
    the shape, and the scale that turns a value back into metres or seconds.
    NODATA marks land and cells no wave reached. `stations.json` holds the
    sample times and each station's record, arrival and peak.
    """
    folder.mkdir(parents=True, exist_ok=True)
    _write_grid(folder / "zmax", result.grid, result.zmax, "m")
    _write_grid(folder / "arrival", result.grid, result.arrival, "s")
    stations = []
    arrivals = result.arrivals()
    for column, placement in enumerate(result.placements):
        record = result.records[:, column]
        stations.append(
            {
                "name": placement.gauge.name,
                "lon": placement.gauge.lon,
                "lat": placement.gauge.lat,
                "cell": {
                    "lon": placement.lon,
                    "lat": placement.lat,
                    "depth": placement.depth,
                    "distance": round(placement.distance),
                },
                "arrival": arrivals[column],
                "peak": round(float(record.max()), 3),
                "series": [round(float(v), 3) for v in record],
            }
        )
    document = {
        "scenario": vars(result.scenario),
        "time": [float(t) for t in result.time],
        "stations": stations,
        "skipped": result.skipped,
    }
    (folder / "stations.json").write_text(json.dumps(document) + "\n")


def _write_grid(stem: Path, grid: Grid, values: Array, unit: str) -> None:
    finite = np.isfinite(values)
    top = float(values[finite].max()) if finite.any() else 0.0
    # The finest scale that keeps the largest value under NODATA.
    scale = top / (NODATA - 1) if top > 0.0 else 1.0
    quantised = np.full(values.shape, NODATA, dtype="<u2")
    quantised[finite] = np.rint(np.maximum(values[finite], 0.0) / scale)
    stem.with_suffix(".u16").write_bytes(quantised[::-1].tobytes())
    header = {
        "west": float(grid.lon[0]),
        "east": float(grid.lon[-1]),
        "south": float(grid.lat[0]),
        "north": float(grid.lat[-1]),
        "width": int(grid.lon.size),
        "height": int(grid.lat.size),
        "scale": scale,
        "nodata": NODATA,
        "unit": unit,
        "order": "rows from north to south",
    }
    stem.with_suffix(".json").write_text(json.dumps(header) + "\n")
