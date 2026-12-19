"""Flood an event's coast with the nonlinear solver and score it on land.

The linear run of `tsunami.events` stops at a 1 arc-minute cell offshore, where
a harbour cell is a few metres deep and the wave is amplified past the record.
This run carries the wave over ETOPO 2022 at 15 arc-seconds with wetting and
drying, and scores it at the event's tide gauges and post-tsunami survey marks.
Given a coastal DEM, it nests a 3 arc-second bay and a 1 arc-second harbour
grid over each of the coast's ports and over each cluster of survey marks the
ports leave out, where the DEM covers it, and scores each gauge and mark on
the finest grid that holds it.

    python -m tsunami.events.flood pisco2007 --source jimenez \
        --bathymetry ETOPO_2022_v1_60s_N90W180_bed.nc \
        --etopo15 ETOPO_2022_v1_15s_N00W090_surface.nc \
                  ETOPO_2022_v1_15s_S15W090_surface.nc \
        --dem Copernicus_DSM_COG_10_S12_00_W078_00_DEM.tif ...
"""

import argparse
import json
import math
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from pathlib import Path

import h5py
import numpy as np
from scipy.cluster.hierarchy import fcluster, linkage
from scipy.interpolate import RegularGridInterpolator

from tsunami.domain import Grid, read_elevation
from tsunami.events.catalogue import EVENTS, Event, Port
from tsunami.events.run import SOURCES, observed, subfaults
from tsunami.flood import Feed, Flood, cascade, open_sea
from tsunami.flood import Grid as Bed
from tsunami.initial import seafloor, surface
from tsunami.inundation.geotiff import read_geotiff
from tsunami.inundation.topography import coastal, mosaic, refine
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
# Each nest's sides are fed from the grid around it at this interval.
SAMPLE = 5.0
EARTH = 6_371_000.0
# A port's bay grid reaches this many degrees past the port and has cells
# this many times finer than the coast's, the 3 arc-seconds between ETOPO's
# 15 and the DEM's 1.
BAY = 0.15
BAY_RATIO = 5
# Survey marks outside every port share a nest when a chain of marks links
# them at most GAP degrees apart. Its harbour grid reaches MARGIN degrees past
# them, so each stretch of surveyed shore is scored at 1 arc-second.
GAP = 0.1
MARGIN = 0.03


@dataclass(frozen=True)
class Harbour:
    """A tide gauge's peak, NaN where there is no record."""

    name: str
    grid: str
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
    grid: str
    lon: float
    lat: float
    observed: float
    model: float
    on_land: bool
    distance: float


@dataclass(frozen=True)
class Coastal:
    """The scores, and the rows and columns of each grid that ran."""

    event: str
    source: str
    grids: dict[str, tuple[int, ...]]
    harbours: list[Harbour]
    marks: list[Scored]


@dataclass(frozen=True)
class _Layer:
    """One grid of the run, the level it started from and the box it scores."""

    name: str
    topography: Grid
    run: Flood
    start: Array
    box: Box


@dataclass(frozen=True)
class _Source:
    """The sea surface and seafloor lift the earthquake leaves at time zero."""

    coarse: Grid
    sea: Array
    part: Grid
    lift: Array


def flood(
    event: Event,
    source: str,
    bathymetry: Path,
    tiles: Sequence[Path],
    cache: Path,
    dem: Sequence[Path] = (),
    terrain: Sequence[Path] = (),
) -> Coastal:
    """Run the source over the event's coast and score its gauges and marks.

    `terrain` holds bare-earth tiles on the DEM's cells, such as DeltaDTM or
    FABDEM, whose ground replaces the DEM's land in the nests.
    """
    if event.coast is None:
        raise ValueError(f"{event.name} has no coast to flood")
    coast = event.coast
    box = coast.box
    faults = subfaults(event, source, cache)
    fine = mosaic([_tile(path, box) for path in tiles if _overlaps(path, box)], *box)
    west, east, south, north = box
    coarse = read_elevation(
        bathymetry, west - 0.5, east + 0.5, south - 0.5, north + 0.5
    )
    part, lift = seafloor(coarse, faults)
    quake = _Source(coarse, surface(coarse, faults), part, lift)
    grid, start = _initial(fine, quake)
    # On a 460 m cell a film under a centimetre is rounding, not flooding.
    run = Flood(grid, start, manning=MANNING, sides="open", dry=1e-5, wet=1e-2)
    layers = [_Layer("coast", fine, run, start, box)]
    feeds: list[Feed] = []
    land = [read_geotiff(path) for path in dem]
    ground = [read_geotiff(path) for path in terrain]
    survey = read_survey(cache / "runups.json")
    ports = (*coast.ports, *_clusters(survey, coast.ports, land, box)) if land else ()
    for port in ports:
        for layer, feed in _nests(port, land, ground, layers[0], quake):
            layers.append(layer)
            feeds.append(feed)

    readings = read_readings(fetch(runups_url(event.ncei), cache / "runups.json"))
    gauges = _gauges(readings, layers)
    series: dict[str, list[float]] = {name: [] for name in gauges}
    times = []
    t = 0.0
    while t < coast.hours * 3600.0:
        t += SAMPLE
        cascade([layer.run for layer in layers], feeds, t, SAMPLE)
        times.append(t)
        for name, (_, layer, cell) in gauges.items():
            series[name].append(float(layer.run.level[cell] - layer.start[cell]))

    harbours = []
    for name, (reading, layer, _) in gauges.items():
        model = np.array(series[name])
        peak = int(model.argmax())
        harbours.append(
            Harbour(
                name=name,
                grid=layer.name,
                ncei=reading.height,
                record=_recorded(event, name, cache),
                model=float(model[peak]),
                minutes=times[peak] / 60.0,
            )
        )
    marks = [
        _score(mark, holder)
        for mark in survey
        if (holder := _innermost(layers, mark.lon, mark.lat)) is not None
    ]
    grids = {layer.name: layer.run.grid.z.shape for layer in layers}
    return Coastal(event.name, source, grids, harbours, marks)


def summary(marks: Sequence[Scored]) -> dict[str, float]:
    """The median ratio of model to survey, the share within 1.5 times, and
    the geometric mean ratio. A survey with no marks gives only the count,
    since a ratio over nothing would be NaN, which strict JSON forbids."""
    ratio = np.array([m.model / m.observed for m in marks if m.observed > 0])
    if not ratio.size:
        return {"marks": 0}
    return {
        "marks": int(ratio.size),
        "median": float(np.median(ratio)),
        "within": float(np.mean((ratio > 1 / 1.5) & (ratio < 1.5))),
        "geometric": float(np.exp(np.log(ratio).mean())),
    }


def _clusters(
    survey: Sequence[Mark], ports: Sequence[Port], land: Sequence[Grid], box: Box
) -> list[Port]:
    """A port over each cluster of marks inside the coast and outside its ports.

    A cluster the DEM tiles do not cover is left out, so its marks score on
    the coast grid. Each takes the name of its first mark.
    """
    loose = [
        mark
        for mark in survey
        if _inside(box, mark.lon, mark.lat)
        and not any(_inside(port.box, mark.lon, mark.lat) for port in ports)
    ]
    points = np.array([(mark.lon, mark.lat) for mark in loose]).reshape(-1, 2)
    # linkage needs two points; fewer form one cluster or none.
    labels = (
        fcluster(linkage(points, "single", "chebyshev"), GAP, criterion="distance")
        if len(loose) > 1
        else np.ones(len(loose), dtype=int)
    )
    taken = {port.name for port in ports}
    clusters = []
    for label in dict.fromkeys(labels.tolist()):
        group = points[labels == label]
        # MARGIN inside the coast's box, so the bay around it has room.
        reach: Box = (
            max(box[0] + MARGIN, float(group[:, 0].min()) - MARGIN),
            min(box[1] - MARGIN, float(group[:, 0].max()) + MARGIN),
            max(box[2] + MARGIN, float(group[:, 1].min()) - MARGIN),
            min(box[3] - MARGIN, float(group[:, 1].max()) + MARGIN),
        )
        if reach[0] >= reach[1] or reach[2] >= reach[3] or not _covered(land, reach):
            continue
        first = loose[int(np.argmax(labels == label))].name
        name, n = first, 1
        while name in taken:
            n += 1
            name = f"{first} {n}"
        taken.add(name)
        clusters.append(Port(name, reach))
    return clusters


def _inside(box: Box, lon: float, lat: float) -> bool:
    return box[0] < lon < box[1] and box[2] < lat < box[3]


def _covered(land: Sequence[Grid], box: Box) -> bool:
    """Whether every corner of the box lies on one of the tiles.

    A box under a degree wide touches at most the four tiles at its corners.
    """
    west, east, south, north = box
    return all(
        any(
            tile.lon[0] - tile.dlon / 2 <= lon <= tile.lon[-1] + tile.dlon / 2
            and tile.lat[0] - tile.dlat / 2 <= lat <= tile.lat[-1] + tile.dlat / 2
            for tile in land
        )
        for lon in (west, east)
        for lat in (south, north)
    )


def _nests(
    port: Port,
    land: Sequence[Grid],
    ground: Sequence[Grid],
    coast: _Layer,
    quake: _Source,
) -> list[tuple[_Layer, Feed]]:
    """The port's bay grid fed by the coast and its harbour grid fed by the bay.

    The bay carries the DEM's shore where it overlaps the harbour grid, so
    both see the same coastline at their shared sides.
    """
    harbour = coastal(land, coast.topography, *port.box, terrain=ground)
    west, east, south, north = port.box
    # A nest's sides are fed half a cell past its outer cells, which must
    # fall between the coast grid's cell centres: the bay stops a coast cell
    # inside them.
    cells = coast.topography
    reach: Box = (
        max(float(cells.lon[0]) + cells.dlon, west - BAY),
        min(float(cells.lon[-1]) - cells.dlon, east + BAY),
        max(float(cells.lat[0]) + cells.dlat, south - BAY),
        min(float(cells.lat[-1]) - cells.dlat, north + BAY),
    )
    bay = refine(coast.topography.dlon / BAY_RATIO, *reach, coast.topography, harbour)
    nests = []
    outer = coast
    for name, topography, box in (
        (f"{port.name} bay", bay, reach),
        (port.name, harbour, port.box),
    ):
        grid, start = _initial(topography, quake)
        feed = Feed(outer.run, grid)
        run = Flood(grid, start, manning=MANNING, sides=feed.sides())
        outer = _Layer(name, topography, run, start, box)
        nests.append((outer, feed))
    return nests


def _initial(topography: Grid, quake: _Source) -> tuple[Bed, Array]:
    """The lifted bed and the sea level at time zero on the topography's cells."""
    elevation = -topography.depth
    bed = elevation + _onto(quake.part, quake.lift, topography, 0.0)
    sea = _onto(quake.coarse, quake.sea, topography, 0.0)
    grid = Bed(
        bed,
        topography.dlon,
        topography.dlat,
        float(topography.lon[0]),
        float(topography.lat[0]),
        spherical=True,
    )
    return grid, np.where(open_sea(elevation), sea, bed)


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


def _innermost(layers: Sequence[_Layer], lon: float, lat: float) -> _Layer | None:
    """The finest grid whose box holds the point, or None outside the coast."""
    holding = [layer for layer in layers if _inside(layer.box, lon, lat)]
    return min(holding, key=lambda layer: layer.topography.dlon, default=None)


def _gauges(
    readings: Sequence[Reading], layers: Sequence[_Layer]
) -> dict[str, tuple[Reading, _Layer, tuple[int, int]]]:
    gauges: dict[str, tuple[Reading, _Layer, tuple[int, int]]] = {}
    for reading in readings:
        if reading.kind != Kind.TIDE_GAUGE or reading.name in gauges:
            continue
        layer = _innermost(layers, reading.lon, reading.lat)
        if layer is None:
            continue
        gauges[reading.name] = (reading, layer, _sea_cell(layer, reading))
    return gauges


def _sea_cell(layer: _Layer, reading: Reading) -> tuple[int, int]:
    """The cell nearest the gauge that is at least GAUGE_DEPTH deep."""
    grid = layer.topography
    sea = np.argwhere(layer.run.depth > GAUGE_DEPTH)
    here = np.array(
        [
            (reading.lat - grid.lat[0]) / grid.dlat,
            (reading.lon - grid.lon[0]) / grid.dlon,
        ]
    )
    row, col = sea[np.argmin(((sea - here) ** 2).sum(axis=1))]
    return int(row), int(col)


def _recorded(event: Event, name: str, cache: Path) -> float:
    record = event.records.get(name)
    if record is None or event.coast is None:
        return math.nan
    wave = observed(event, record, cache)
    t = wave.seconds_since(event.origin)
    keep = (t > 0) & (t < event.coast.hours * 3600.0)
    return float(np.nanmax(wave.height[keep])) if keep.any() else math.nan


def _score(mark: Mark, layer: _Layer) -> Scored:
    grid = layer.topography
    bed = layer.run.grid.z
    top = layer.run.max_surface
    lat, lon = np.meshgrid(grid.lat, grid.lon, indexing="ij")
    wet = top - bed > FILM
    flooded = wet & (bed > 0.0)
    metres = EARTH * np.hypot(
        np.radians(lon - mark.lon) * math.cos(math.radians(mark.lat)),
        np.radians(lat - mark.lat),
    )
    near = flooded & (metres < RADIUS)
    if near.any():
        model, on_land, distance = float(top[near].max()), True, 0.0
    else:
        cell = np.unravel_index(np.where(wet, metres, np.inf).argmin(), metres.shape)
        model, on_land, distance = float(top[cell]), False, float(metres[cell])
    return Scored(
        mark.name,
        layer.name,
        mark.lon,
        mark.lat,
        mark.height,
        model,
        on_land,
        distance,
    )


def main(argv: list[str] | None = None) -> None:
    coasts = [name for name, event in EVENTS.items() if event.coast is not None]
    parser = argparse.ArgumentParser(prog="python -m tsunami.events.flood")
    parser.add_argument("event", choices=coasts)
    parser.add_argument("--source", choices=SOURCES, default="usgs")
    parser.add_argument("--bathymetry", type=Path, required=True, help="ETOPO 60s")
    parser.add_argument("--etopo15", type=Path, nargs="+", required=True)
    parser.add_argument(
        "--dem",
        type=Path,
        nargs="+",
        default=[],
        help="Copernicus GLO-30 tiles covering the ports; survey marks off "
        "them score on the coast grid, and without tiles no nests run",
    )
    parser.add_argument(
        "--terrain",
        type=Path,
        nargs="+",
        default=[],
        help="bare-earth tiles on the DEM's cells (DeltaDTM, FABDEM) "
        "covering every nest",
    )
    parser.add_argument("--cache", type=Path, default=Path("observations"))
    parser.add_argument("--out", type=Path, default=Path("results"))
    args = parser.parse_args(argv)

    result = flood(
        EVENTS[args.event],
        args.source,
        args.bathymetry,
        args.etopo15,
        args.cache / args.event,
        args.dem,
        args.terrain,
    )
    args.out.mkdir(parents=True, exist_ok=True)
    report = {**asdict(result), "summary": summary(result.marks)}
    path = args.out / f"{args.event}-{args.source}-flood.json"
    path.write_text(json.dumps(report, indent=2) + "\n")
    for h in result.harbours:
        print(
            f"{h.name} ({h.grid}): model {h.model:.2f} m at {h.minutes:.0f} min, "
            f"NCEI {h.ncei:.2f} m, record {h.record:.2f} m"
        )
    print(json.dumps(report["summary"]))


if __name__ == "__main__":
    main()
