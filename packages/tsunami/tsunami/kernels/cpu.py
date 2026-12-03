"""The leapfrog on the CPU, compiled by numba and parallel over rows.

A step is two passes over the grid: one updates every face's discharge from
the elevation, the next updates every cell's elevation from the discharge
and, when tracked, its maximum and arrival. Each thread takes whole rows and
runs every source through a row before the next, so a row of coefficients
stays in cache across the batch while the innermost loop runs along
contiguous longitudes, which the compiler vectorises.
"""

from collections.abc import Callable
from typing import cast

import numba
import numpy as np

from tsunami.kernels import Cells, Floats, Leapfrog
from tsunami.source.geo import Array

# Numba lacks type stubs for prange; keep this alias typed for mypy.
prange = cast("Callable[[int, int], range]", numba.prange)


class Cpu:
    """The state of a batch of sources stepped by numba on all cores."""

    def __init__(
        self, leapfrog: Leapfrog, uplift: Array, *, track: bool, threshold: float
    ) -> None:
        k, ny, nx = uplift.shape
        dtype = leapfrog.gx.dtype
        self._leapfrog = leapfrog
        self._z = np.ascontiguousarray(np.where(leapfrog.wet, uplift, 0.0), dtype=dtype)
        self._m = np.zeros((k, ny, nx + 1), dtype=dtype)
        self._n = np.zeros((k, ny + 1, nx), dtype=dtype)
        self._track = track
        self._threshold = threshold
        if track:
            self._zmax = self._z.copy()
            self._arrival = np.where(np.abs(self._z) > threshold, 0.0, np.nan)
        else:
            self._zmax = np.zeros((1, 1, 1), dtype=dtype)
            self._arrival = np.zeros((1, 1, 1))
        self._steps = 0

    @property
    def sources(self) -> int:
        return int(self._z.shape[0])

    def advance(self, steps: int) -> None:
        lf = self._leapfrog
        _advance(
            self._z,
            self._m,
            self._n,
            lf.gx,
            lf.gy,
            lf.edge,
            lf.ax,
            lf.ay,
            lf.cos_f,
            self._zmax,
            self._arrival,
            self._track,
            self._threshold,
            self._steps,
            steps,
            lf.dt,
        )
        self._steps += steps

    def sample(self, rows: Cells, cols: Cells) -> Array:
        return np.asarray(self._z[:, rows, cols].T, dtype=np.float64)

    def fields(self) -> tuple[Array, Array, Array]:
        if not self._track:
            raise ValueError("this backend does not track maxima")
        return (
            self._z.astype(np.float64),
            self._zmax.astype(np.float64),
            self._arrival,
        )


@numba.njit(cache=True, parallel=True)
def _advance(
    z: Floats,
    m: Floats,
    n: Floats,
    gx: Floats,
    gy: Floats,
    edge: Floats,
    ax: Floats,
    ay: Floats,
    cos_f: Floats,
    zmax: Floats,
    arrival: Array,
    track: bool,
    threshold: float,
    done: int,
    steps: int,
    dt: float,
) -> None:
    k, ny, nx = z.shape
    for step in range(steps):
        t = (done + step + 1) * dt
        # Discharge: row j's east faces and its south face, from z alone.
        for j in prange(0, ny + 1):
            for s in range(k):
                if j < ny:
                    for i in range(1, nx):
                        m[s, j, i] -= gx[j, i] * (z[s, j, i] - z[s, j, i - 1])
                    # Outward discharge of a wave leaving normal to the edge: c z.
                    m[s, j, 0] = -edge[j, 0] * z[s, j, 0]
                    m[s, j, nx] = edge[j, nx - 1] * z[s, j, nx - 1]
                if j == 0:
                    for i in range(nx):
                        n[s, 0, i] = -edge[0, i] * z[s, 0, i]
                elif j == ny:
                    for i in range(nx):
                        n[s, ny, i] = edge[ny - 1, i] * z[s, ny - 1, i]
                else:
                    for i in range(nx):
                        n[s, j, i] -= gy[j, i] * (z[s, j, i] - z[s, j - 1, i])
        # Elevation from the new discharge, then its maximum and arrival.
        for j in prange(0, ny):
            a = ax[j]
            south = ay[j] * cos_f[j]
            north = ay[j] * cos_f[j + 1]
            for s in range(k):
                for i in range(nx):
                    z[s, j, i] -= a * (m[s, j, i + 1] - m[s, j, i]) + (
                        north * n[s, j + 1, i] - south * n[s, j, i]
                    )
                if track:
                    for i in range(nx):
                        if z[s, j, i] > zmax[s, j, i]:
                            zmax[s, j, i] = z[s, j, i]
                        if np.isnan(arrival[s, j, i]) and abs(z[s, j, i]) > threshold:
                            arrival[s, j, i] = t
