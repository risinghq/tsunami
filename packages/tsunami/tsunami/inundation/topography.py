"""Topography for an inundation run: land from a DEM, sea from bathymetry.

A coastal DEM such as Copernicus GLO-30 gives land heights and sets the sea
to exactly 0 m. A global grid such as ETOPO 2022 gives depths but smears the
shore over its 15" cells. `merge` takes each from where it is reliable, and
`write_topo` writes the result in the format GeoClaw reads.
"""

from collections.abc import Sequence
from pathlib import Path

import h5py
import numpy as np
import numpy.typing as npt

from tsunami.domain import Grid, read_elevation
from tsunami.source.geo import Array

_Index = npt.NDArray[np.intp]

# Pixel centres of tiles on one lattice agree to this fraction of a cell.
_LATTICE_TOL = 1e-3

# DeltaDTM maps the ground up to 30 m and gives every higher cell 30 m.
TERRAIN_TOP = 30.0


def mosaic(
    tiles: Sequence[Grid], west: float, east: float, south: float, north: float
) -> Grid:
    """Cut the cells with centres inside the bounds from tiles on one lattice.

    Every tile must share the first tile's step and lie on its lattice, as
    the Copernicus tiles do, and the tiles together must cover the window.
    A tile's missing cells stay NaN.
    """
    if not tiles:
        raise ValueError("no tiles")
    first = tiles[0]
    step = first.dlon
    lon = _axis(first.lon[0], step, west, east)
    lat = _axis(first.lat[0], first.dlat, south, north)
    out = np.empty((lat.size, lon.size))
    covered = np.zeros(out.shape, dtype=bool)
    for tile in tiles:
        cols = _place(tile.lon, lon, step)
        rows = _place(tile.lat, lat, first.dlat)
        cells = np.ix_(rows[1], cols[1])
        out[cells] = tile.depth[np.ix_(rows[0], cols[0])]
        covered[cells] = True
    if not covered.all():
        raise ValueError("the tiles do not cover the window")
    return Grid(lon=lon, lat=lat, depth=out)


def read_tiles(
    paths: Sequence[Path], west: float, east: float, south: float, north: float
) -> Grid:
    """Cut the bounds from ETOPO tiles, reading only those that overlap them."""
    cuts = []
    for path in paths:
        with h5py.File(path, "r") as nc:
            lon, lat = nc["lon"][:], nc["lat"][:]
        w, e = max(west, lon[0]), min(east, lon[-1])
        s, n = max(south, lat[0]), min(north, lat[-1])
        if w < e and s < n:
            cuts.append(read_elevation(path, w, e, s, n))
    return mosaic(cuts, west, east, south, north)


def _axis(start: float, step: float, low: float, high: float) -> Array:
    first = np.ceil((low - start) / step - _LATTICE_TOL)
    last = np.floor((high - start) / step + _LATTICE_TOL)
    return start + np.arange(first, last + 1) * step


def _place(axis: Array, target: Array, step: float) -> tuple[_Index, _Index]:
    # Indices into the tile's axis and the target's of the centres they share.
    index = (axis - target[0]) / step
    nearest = np.rint(index)
    if np.abs(index - nearest).max() > _LATTICE_TOL:
        raise ValueError("a tile is off the first tile's lattice")
    inside = (nearest >= 0) & (nearest < target.size)
    return np.flatnonzero(inside), nearest[inside].astype(int)


def bilinear(grid: Grid, lon: Array, lat: Array) -> Array:
    """Interpolate the grid's depth at points whose lon and lat broadcast.

    Points beyond the outer cell centres take the nearest edge value.
    """
    x = np.clip((lon - grid.lon[0]) / grid.dlon, 0, grid.lon.size - 1)
    y = np.clip((lat - grid.lat[0]) / grid.dlat, 0, grid.lat.size - 1)
    i = np.minimum(x.astype(int), grid.lon.size - 2)
    j = np.minimum(y.astype(int), grid.lat.size - 2)
    fx, fy = x - i, y - j
    d = grid.depth
    south = d[j, i] * (1 - fx) + d[j, i + 1] * fx
    north = d[j + 1, i] * (1 - fx) + d[j + 1, i + 1] * fx
    out: Array = south * (1 - fy) + north * fy
    return out


def within(grid: Grid, lon: Array, lat: Array) -> Array:
    """Interpolate like bilinear, and give 0 past the outer cell centres.

    An uplift is known on a window; beyond it the ground did not move.
    """
    inside = (lon >= grid.lon[0]) & (lon <= grid.lon[-1])
    inside = inside & (lat >= grid.lat[0]) & (lat <= grid.lat[-1])
    return np.where(inside, bilinear(grid, lon, lat), 0.0)


def merge(
    land: Grid, sea: Grid, terrain: Grid | None = None, *, shallowest: float = 1.0
) -> Grid:
    """Take land heights from the DEM and depths at its sea from bathymetry.

    A DEM cell at exactly 0 m is sea and takes the bathymetry interpolated
    to it, at least `shallowest` metres deep: the coarse grid's shore can
    leave land where the DEM shows water. Every other cell is land. It takes
    the bare ground of `terrain`, on the DEM's cells, where that has a value
    below TERRAIN_TOP, and the DEM elsewhere.
    """
    water = land.depth == 0.0
    ground = land.depth
    if terrain is not None:
        if terrain.depth.shape != ground.shape or not (
            np.allclose(terrain.lon, land.lon, atol=_LATTICE_TOL * land.dlon, rtol=0)
            and np.allclose(
                terrain.lat, land.lat, atol=_LATTICE_TOL * land.dlat, rtol=0
            )
        ):
            raise ValueError("the terrain is not on the DEM's cells")
        # False for NaN, so a missing cell keeps the DEM too.
        mapped = terrain.depth > -TERRAIN_TOP
        ground = np.where(mapped, terrain.depth, ground)
    depth = np.maximum(bilinear(sea, land.lon[None, :], land.lat[:, None]), shallowest)
    merged = np.where(water, depth, ground)
    if np.isnan(merged).any():
        raise ValueError("the DEM misses cells in the window")
    return Grid(lon=land.lon, lat=land.lat, depth=merged)


def coastal(
    land: Sequence[Grid],
    sea: Grid,
    west: float,
    east: float,
    south: float,
    north: float,
    terrain: Sequence[Grid] = (),
) -> Grid:
    """The DEM tiles' land and the sea's depths over the bounds, on the DEM's cells."""
    cut = mosaic(land, west, east, south, north)
    ground = mosaic(terrain, west, east, south, north) if terrain else None
    return merge(cut, sea, ground)


def refine(
    step: float,
    west: float,
    east: float,
    south: float,
    north: float,
    coarse: Grid,
    fine: Grid,
) -> Grid:
    """A grid of `step` degrees over the bounds: fine where it reaches, coarse beyond.

    It is the level between a coarse grid and a fine one nested inside it,
    so the fine grid's shore and harbour carry into the level that feeds it.
    """
    lon = np.arange(west + step / 2, east, step)
    lat = np.arange(south + step / 2, north, step)
    depth = bilinear(coarse, lon[None, :], lat[:, None])
    inside = (
        (lon[None, :] >= fine.lon[0])
        & (lon[None, :] <= fine.lon[-1])
        & (lat[:, None] >= fine.lat[0])
        & (lat[:, None] <= fine.lat[-1])
    )
    depth = np.where(inside, bilinear(fine, lon[None, :], lat[:, None]), depth)
    return Grid(lon=lon, lat=lat, depth=depth)


def write_topo(path: Path, grid: Grid) -> Path:
    """Write the grid's elevation as GeoClaw topotype 3, in metres up.

    The header names the lower-left cell's centre, so GeoClaw places each
    value at its cell centre, and rows run from north to south.
    """
    if abs(grid.dlon - grid.dlat) > _LATTICE_TOL * grid.dlon:
        raise ValueError("topotype 3 needs equal steps in lon and lat")
    header = (
        f"{grid.lon.size:d} ncols\n"
        f"{grid.lat.size:d} nrows\n"
        f"{grid.lon[0]:.12f} xllcenter\n"
        f"{grid.lat[0]:.12f} yllcenter\n"
        f"{grid.dlon:.15f} cellsize\n"
        "-99999 nodata_value\n"
    )
    rows = "".join(
        " ".join(f"{value:.3f}" for value in row) + "\n" for row in -grid.depth[::-1]
    )
    path.write_text(header + rows)
    return path
