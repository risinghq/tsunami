"""The flooding a GeoClaw run recorded on its fgmax grid.

GeoClaw writes fgmax0001.txt with one line per point: lon, lat, the AMR
level that last updated it, the bed elevation B after the seafloor moved,
the maximum water depth, its time and the arrival time. Points no level
reached hold a large negative fill.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Self

import numpy as np
import numpy.typing as npt

from tsunami.domain import Grid
from tsunami.inundation.box import Box
from tsunami.inundation.topography import within
from tsunami.source.geo import EARTH_RADIUS, Array, offsets

# Water shallower than this, in metres, is dry: GeoClaw's dry tolerance.
DRY = 1e-3

# Values below this are GeoClaw's fill for a point it never updated.
_UNSET = -1e3

# Flooded points measured against the coast per batch, to bound memory.
_BATCH = 4096


@dataclass(frozen=True)
class Maxima:
    """Per fgmax point: position, bed elevation after the event, max depth."""

    lon: Array
    lat: Array
    bed: Array
    depth: Array
    arrival: Array

    def within(self, box: Box) -> Self:
        """The points inside the box."""
        inside = (self.lon >= box.west) & (self.lon <= box.east)
        inside &= (self.lat >= box.south) & (self.lat <= box.north)
        return type(self)(**{name: held[inside] for name, held in vars(self).items()})


@dataclass(frozen=True)
class Flooding:
    """How far and how deep the sea came onto land that was dry before.

    Depths are in metres, the area in square kilometres and the reach in
    kilometres from the nearest sea point on the shore.
    """

    area: float
    deepest: float
    deepest_at: tuple[float, float]
    reach: float
    reach_at: tuple[float, float]


def read_fgmax(path: Path) -> Maxima:
    """Read fgmax0001.txt as written with one fgmax value per point."""
    d = np.loadtxt(path, ndmin=2)
    if d.shape[1] != 7:
        raise ValueError(f"{path} has {d.shape[1]} columns, expected 7")
    unset = d[:, 4] < _UNSET
    depth = np.where(unset, 0.0, d[:, 4])
    bed = np.where(unset, np.nan, d[:, 3])
    return Maxima(lon=d[:, 0], lat=d[:, 1], bed=bed, depth=depth, arrival=d[:, 6])


def flooding(maxima: Maxima, uplift: Grid) -> Flooding:
    """Measure the flooding on the points that were land before the event.

    `uplift` holds the seafloor's rise in its depth field. Subtracting it
    from the bed gives the elevation before the event, so land that sank
    and flooded counts as flooded land. The points must form a full
    rectangular grid, as a point_style 2 fgmax grid does.
    """
    elevation = maxima.bed - within(uplift, maxima.lon, maxima.lat)
    land = elevation > 0.0
    wet = land & (maxima.depth > DRY)
    if not wet.any():
        return Flooding(0.0, 0.0, (np.nan, np.nan), 0.0, (np.nan, np.nan))
    deepest = int(np.argmax(np.where(wet, maxima.depth, -np.inf)))
    # A point GeoClaw never reached has no elevation and is neither.
    sea = elevation <= 0.0
    shore = _shore(maxima.lon, maxima.lat, land, sea)
    reach, where = _farthest(maxima.lon[wet], maxima.lat[wet], shore)
    return Flooding(
        area=float(_cell_areas(maxima.lon, maxima.lat)[wet].sum() / 1e6),
        deepest=float(maxima.depth[deepest]),
        deepest_at=(float(maxima.lon[deepest]), float(maxima.lat[deepest])),
        reach=reach / 1e3,
        reach_at=where,
    )


def _grid_index(
    lon: Array, lat: Array
) -> tuple[npt.NDArray[np.intp], npt.NDArray[np.intp], int, int]:
    xs, col = np.unique(lon, return_inverse=True)
    ys, row = np.unique(lat, return_inverse=True)
    if xs.size * ys.size != lon.size:
        raise ValueError("the fgmax points do not form a full grid")
    return row, col, ys.size, xs.size


def _shore(
    lon: Array, lat: Array, land: npt.NDArray[np.bool_], sea: npt.NDArray[np.bool_]
) -> Array:
    # Sea points with land among their four neighbours, as (lon, lat) pairs.
    row, col, ny, nx = _grid_index(lon, lat)
    grid = np.zeros((ny, nx), dtype=bool)
    grid[row, col] = land
    padded = np.pad(grid, 1)
    near = padded[:-2, 1:-1] | padded[2:, 1:-1] | padded[1:-1, :-2] | padded[1:-1, 2:]
    shore = sea & near[row, col]
    return np.column_stack([lon[shore], lat[shore]])


def _farthest(
    lon: Array, lat: Array, shore: Array
) -> tuple[float, tuple[float, float]]:
    # The flooded point farthest from its nearest shore point, in metres.
    if shore.size == 0:
        raise ValueError("the fgmax grid holds no shore")
    lon0, lat0 = float(shore[:, 0].mean()), float(shore[:, 1].mean())
    sx, sy = offsets(shore[:, 0], shore[:, 1], lon0, lat0)
    px, py = offsets(lon, lat, lon0, lat0)
    nearest = np.empty(lon.size)
    for start in range(0, lon.size, _BATCH):
        part = slice(start, start + _BATCH)
        dx = px[part, None] - sx[None, :]
        dy = py[part, None] - sy[None, :]
        nearest[part] = np.sqrt(dx * dx + dy * dy).min(axis=1)
    far = int(np.argmax(nearest))
    return float(nearest[far]), (float(lon[far]), float(lat[far]))


def _cell_areas(lon: Array, lat: Array) -> Array:
    # Each point's cell, in square metres, from the grid's own spacing.
    step_x = float(np.diff(np.unique(lon)).min())
    step_y = float(np.diff(np.unique(lat)).min())
    side = EARTH_RADIUS * np.radians(1.0)
    area: Array = side * step_x * np.cos(np.radians(lat)) * side * step_y
    return area
