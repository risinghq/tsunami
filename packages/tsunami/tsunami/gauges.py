"""Gauges at any longitude and latitude, placed on a model grid."""

from dataclasses import dataclass

import numpy as np

from tsunami.domain import Grid
from tsunami.source.geo import offsets


@dataclass(frozen=True)
class Gauge:
    name: str
    lon: float
    lat: float


@dataclass(frozen=True)
class Placement:
    """The wet cell that records a gauge and how far it lies from it."""

    gauge: Gauge
    row: int
    col: int
    lon: float
    lat: float
    depth: float
    distance: float


def place(gauge: Gauge, grid: Grid, search: int = 3) -> Placement:
    """Return the nearest wet cell within search cells of the gauge's own.

    A tide gauge in a harbour often falls on a land cell of a coarse grid, so
    the nearest sea cell records it. The placement keeps that cell's position
    and its distance in metres from the gauge.
    """
    lon = grid.lon[0] + (gauge.lon - grid.lon[0]) % 360.0
    col = round((lon - grid.lon[0]) / grid.dlon)
    row = round((gauge.lat - grid.lat[0]) / grid.dlat)
    if not (0 <= row < grid.lat.size and 0 <= col < grid.lon.size):
        raise ValueError(f"gauge {gauge.name} lies outside the grid")
    rows = slice(max(row - search, 0), row + search + 1)
    cols = slice(max(col - search, 0), col + search + 1)
    lat2, lon2 = np.meshgrid(grid.lat[rows], grid.lon[cols], indexing="ij")
    east, north = offsets(lon2, lat2, gauge.lon, gauge.lat)
    distance = np.where(grid.wet[rows, cols], np.hypot(east, north), np.inf)
    nearest = np.unravel_index(np.argmin(distance), distance.shape)
    if not np.isfinite(distance[nearest]):
        raise ValueError(
            f"gauge {gauge.name} has no sea cell within {search} cells; "
            "use a finer grid or a wider search"
        )
    r, c = rows.start + int(nearest[0]), cols.start + int(nearest[1])
    return Placement(
        gauge=gauge,
        row=r,
        col=c,
        lon=float(grid.lon[c]),
        lat=float(grid.lat[r]),
        depth=float(grid.depth[r, c]),
        distance=float(distance[nearest]),
    )
