"""Model domains: water depth on a regular longitude and latitude grid."""

from dataclasses import dataclass
from pathlib import Path

import h5py
import numpy as np
import numpy.typing as npt

from tsunami.source.geo import Array

# Spacings that differ by less than this, in degrees, count as equal. GEBCO
# stores its axes in float64, so a 15 arc-second step is exact to ~1e-12.
_SPACING_TOL = 1e-9

# The elevation variable's name in GEBCO and in ETOPO 2022.
_ELEVATION = ("elevation", "z")


@dataclass(frozen=True)
class Grid:
    """Water depth at cell centres, shape (len(lat), len(lon)).

    Depth is in metres and positive at sea; land is zero or negative. Both
    axes increase at a constant step. Longitudes may run past 180 so that a
    domain can cross the antimeridian without a jump.
    """

    lon: Array
    lat: Array
    depth: Array

    def __post_init__(self) -> None:
        if self.depth.shape != (self.lat.size, self.lon.size):
            raise ValueError(
                f"depth has shape {self.depth.shape}, "
                f"expected {(self.lat.size, self.lon.size)}"
            )
        for name, axis in (("lon", self.lon), ("lat", self.lat)):
            if axis.size < 2 or np.ptp(np.diff(axis)) > _SPACING_TOL:
                raise ValueError(f"{name} must hold two or more evenly spaced values")
            if axis[1] <= axis[0]:
                raise ValueError(f"{name} must increase")

    @property
    def dlon(self) -> float:
        return float(self.lon[1] - self.lon[0])

    @property
    def dlat(self) -> float:
        return float(self.lat[1] - self.lat[0])

    @property
    def wet(self) -> npt.NDArray[np.bool_]:
        return self.depth > 0.0


def coarsen(grid: Grid, factor: int) -> Grid:
    """Average blocks of factor by factor cells into one.

    Elevation is averaged over land and sea alike, so a coastal block is wet
    when its mean lies below sea level. Rows and columns past the last whole
    block are dropped.
    """
    if factor < 1:
        raise ValueError("factor must be at least 1")
    ny, nx = grid.lat.size // factor, grid.lon.size // factor
    if ny < 2 or nx < 2:
        raise ValueError(f"a factor of {factor} leaves fewer than two cells per axis")
    depth = grid.depth[: ny * factor, : nx * factor]
    blocks = depth.reshape(ny, factor, nx, factor).mean(axis=(1, 3))
    lon = grid.lon[: nx * factor].reshape(nx, factor).mean(axis=1)
    lat = grid.lat[: ny * factor].reshape(ny, factor).mean(axis=1)
    return Grid(lon=lon, lat=lat, depth=blocks)


def spacing(path: Path) -> float:
    """Return the longitude step of a GEBCO or ETOPO 2022 file, in degrees."""
    with h5py.File(path, "r") as nc:
        return float(nc["lon"][1] - nc["lon"][0])


def read_elevation(
    path: Path,
    west: float,
    east: float,
    south: float,
    north: float,
    step: float | None = None,
) -> Grid:
    """Cut a domain from a global GEBCO or ETOPO 2022 grid in NetCDF-4.

    The domain runs eastward from west to east, so west=120 and east=-70 spans
    the Pacific across the antimeridian. Cells whose centres fall inside the
    bounds are read. With a step in degrees, the cut is averaged down to it;
    the step must be a whole multiple of the file's own (15 arc-seconds for
    GEBCO 2024, 15, 30 or 60 for ETOPO 2022). Only the window is read from
    disk.
    """
    if north <= south:
        raise ValueError("north must lie above south")
    west = (west + 180.0) % 360.0 - 180.0
    span = (east - west) % 360.0 or 360.0
    with h5py.File(path, "r") as nc:
        name = next((v for v in _ELEVATION if v in nc), None)
        if name is None:
            raise ValueError(f"{path} holds none of the variables {_ELEVATION}")
        lon = np.asarray(nc["lon"][:], dtype=np.float64)
        lat = np.asarray(nc["lat"][:], dtype=np.float64)
        rows = np.flatnonzero((lat >= south) & (lat <= north))
        if rows.size < 2:
            raise ValueError("the window holds fewer than two rows")
        r0, r1 = rows[0], rows[-1] + 1
        pieces: list[tuple[Array, Array]] = []
        for shift in (0.0, 360.0):
            cols = np.flatnonzero(
                (lon + shift >= west - _SPACING_TOL)
                & (lon + shift <= west + span + _SPACING_TOL)
            )
            if cols.size:
                c0, c1 = cols[0], cols[-1] + 1
                elevation = np.asarray(nc[name][r0:r1, c0:c1], np.float64)
                pieces.append((lon[c0:c1] + shift, elevation))
    native = Grid(
        lon=np.concatenate([p[0] for p in pieces]),
        lat=lat[r0:r1],
        depth=-np.concatenate([p[1] for p in pieces], axis=1),
    )
    if step is None:
        return native
    factor = round(step / native.dlon)
    if factor < 1 or abs(factor * native.dlon - step) > _SPACING_TOL:
        raise ValueError(
            f"step {step} is not a whole multiple of the file's {native.dlon}"
        )
    return coarsen(native, factor)
