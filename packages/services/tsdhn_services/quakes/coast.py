"""Measure how far an epicentre lies from the sea on the forecast bathymetry."""

import math
from pathlib import Path

import numpy as np

from tsunami.domain import read_elevation

__all__ = ["EARTH_KM", "Coast", "kilometres"]

EARTH_KM = 6371.0
_DEGREE_KM = math.pi * EARTH_KM / 180.0


def kilometres(lon1: float, lat1: float, lon2: float, lat2: float) -> float:
    """Return the great-circle distance between two points on the sphere."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_KM * math.asin(math.sqrt(min(1.0, h)))


class Coast:
    """The distance from a point to the nearest sea cell of a bathymetry grid.

    A sea cell is one below sea level. The point's own cell being sea counts as
    zero. A point with no sea cell within `radius` kilometres has no distance.
    """

    def __init__(self, bathymetry: Path, radius: float) -> None:
        self._bathymetry = bathymetry
        self._radius = radius

    def __call__(self, lon: float, lat: float) -> float | None:
        dlat = self._radius / _DEGREE_KM
        dlon = dlat / max(math.cos(math.radians(lat)), 0.01)
        grid = read_elevation(
            self._bathymetry, lon - dlon, lon + dlon, lat - dlat, lat + dlat
        )
        row = int(np.abs(grid.lat - lat).argmin())
        col = int(np.abs((grid.lon - lon + 180.0) % 360.0 - 180.0).argmin())
        if grid.depth[row, col] > 0:
            return 0.0
        rows, cols = np.nonzero(grid.depth > 0)
        nearest = min(
            (
                kilometres(lon, lat, float(grid.lon[c]), float(grid.lat[r]))
                for r, c in zip(rows, cols, strict=True)
            ),
            default=None,
        )
        if nearest is None or nearest > self._radius:
            return None
        return nearest
