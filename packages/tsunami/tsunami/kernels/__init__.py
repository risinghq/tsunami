"""Backends that step the leapfrog of `tsunami.propagation`.

A backend holds the state of a batch of sources on one grid: elevation at
cell centres and discharge on the faces, each of shape (sources, ...) with
the sources on the first axis. It advances them in whole steps and hands
back gauge samples and, when it tracks them, each cell's maximum and
arrival. `Leapfrog` holds what every backend needs from the grid.
"""

import math
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Protocol

import numpy as np
import numpy.typing as npt

from tsunami.domain import Grid
from tsunami.source.geo import EARTH_RADIUS, Array

GRAVITY = 9.80665

# Coefficients and state in the precision a backend steps in.
type Floats = npt.NDArray[np.floating[Any]]
type Cells = npt.NDArray[np.intp]


@dataclass(frozen=True)
class Leapfrog:
    """A grid's step coefficients, in the precision a backend steps in.

    For elevation z, east discharge m and north discharge n:
    m -= gx * (z east - z west) and n -= gy * (z north - z south) on each
    inner face; z -= ax * (m east - m west) + ay * (n north * cos north - n
    south * cos south) in each cell. An outer face carries edge * z out.
    wet marks the cells where an uplift counts.
    """

    ax: Floats
    ay: Floats
    cos_f: Floats
    gx: Floats
    gy: Floats
    edge: Floats
    wet: npt.NDArray[np.bool_]
    dt: float

    @classmethod
    def of(
        cls, grid: Grid, min_depth: float, dt: float, dtype: np.dtype[Any]
    ) -> Leapfrog:
        wet = grid.wet
        depth = np.where(wet, np.maximum(grid.depth, min_depth), 0.0)
        phi = np.radians(grid.lat)
        dlam, dphi = math.radians(grid.dlon), math.radians(grid.dlat)
        cos_c = np.cos(phi)
        # Latitudes of the south face of each row and the north face of the last.
        cos_f = np.cos(np.append(phi - dphi / 2, phi[-1] + dphi / 2))
        ax = dt / (EARTH_RADIUS * cos_c * dlam)
        ay = dt / (EARTH_RADIUS * cos_c * dphi)

        # A face carries discharge only with water on both sides.
        gx = np.zeros((grid.lat.size, grid.lon.size + 1))
        both = (depth[:, 1:] > 0) & (depth[:, :-1] > 0)
        face = GRAVITY * 0.5 * (depth[:, 1:] + depth[:, :-1]) * ax[:, None]
        gx[:, 1:-1] = np.where(both, face, 0.0)
        gy = np.zeros((grid.lat.size + 1, grid.lon.size))
        both = (depth[1:] > 0) & (depth[:-1] > 0)
        face = GRAVITY * 0.5 * (depth[1:] + depth[:-1]) * dt / (EARTH_RADIUS * dphi)
        gy[1:-1] = np.where(both, face, 0.0)
        edge = np.sqrt(GRAVITY * depth)
        return cls(
            ax=ax.astype(dtype),
            ay=ay.astype(dtype),
            cos_f=cos_f.astype(dtype),
            gx=gx.astype(dtype),
            gy=gy.astype(dtype),
            edge=edge.astype(dtype),
            wet=wet,
            dt=dt,
        )


class Backend(Protocol):
    """The state of a batch of sources and the steps that advance it."""

    @property
    def sources(self) -> int: ...

    def advance(self, steps: int) -> None:
        """Advance every source by `steps` time steps."""

    def sample(self, rows: Cells, cols: Cells) -> Array:
        """Return the elevation at the cells, shape (cells, sources)."""

    def fields(self) -> tuple[Array, Array, Array]:
        """Return the elevation, maximum and arrival, (sources, lat, lon).

        Only a backend made with track=True has the last two.
        """


# Make a backend: the coefficients, the uplift (sources, lat, lon), whether
# to keep each cell's maximum and arrival, and the arrival's threshold.
Factory = Callable[..., Backend]


def backend(name: str) -> Factory:
    """Return the backend factory registered as name."""
    if name == "cpu":
        from tsunami.kernels.cpu import Cpu

        return Cpu
    raise ValueError(f"no kernel backend {name!r}; use 'cpu'")
