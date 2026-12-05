"""The leapfrog on the CPU, compiled by numba and parallel over rows.

A step updates every face's discharge from the elevation, then every cell's
elevation from the discharge and, when tracked, its maximum and arrival. One
sweep does both: a row's elevation is final once the faces around it are, and
no later face reads the old value. Each thread sweeps its own block of rows.
"""

from collections.abc import Callable
from typing import cast

import numba
import numpy as np

from tsunami.kernels import Cells, Floats, Leapfrog
from tsunami.source.geo import Array

# Numba ships no type stubs, so the cast gives mypy the type of prange.
prange = cast(Callable[[int], range], numba.prange)


class Cpu:
    """One source's state, stepped by numba on all cores."""

    def __init__(
        self, leapfrog: Leapfrog, uplift: Array, *, track: bool, threshold: float
    ) -> None:
        ny, nx = uplift.shape
        dtype = leapfrog.gx.dtype
        self._leapfrog = leapfrog
        self._z = np.ascontiguousarray(np.where(leapfrog.wet, uplift, 0.0), dtype=dtype)
        self._m = np.zeros((ny, nx + 1), dtype=dtype)
        self._n = np.zeros((ny + 1, nx), dtype=dtype)
        self._track = track
        self._threshold = threshold
        if track:
            self._zmax = self._z.copy()
            self._arrival = np.where(np.abs(self._z) > threshold, 0.0, np.nan)
        else:
            self._zmax = np.zeros((1, 1), dtype=dtype)
            self._arrival = np.zeros((1, 1))
        self._steps = 0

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
            min(numba.get_num_threads(), self._z.shape[0]),
        )
        self._steps += steps

    def sample(self, rows: Cells, cols: Cells) -> Floats:
        sampled: Floats = self._z[rows, cols]
        return sampled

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
    blocks: int,
) -> None:
    ny, nx = z.shape
    for step in range(steps):
        t = (done + step + 1) * dt
        # Outward discharge of a wave leaving normal to an edge: c z.
        for i in range(nx):
            n[0, i] = -edge[0, i] * z[0, i]
            n[ny, i] = edge[ny - 1, i] * z[ny - 1, i]
        # The faces between two blocks, before either changes its elevation.
        for block in range(1, blocks):
            j = block * ny // blocks
            for i in range(nx):
                n[j, i] -= gy[j, i] * (z[j, i] - z[j - 1, i])
        for block in prange(blocks):
            first = block * ny // blocks
            last = (block + 1) * ny // blocks - 1
            for j in range(first, last + 1):
                for i in range(1, nx):
                    m[j, i] -= gx[j, i] * (z[j, i] - z[j, i - 1])
                m[j, 0] = -edge[j, 0] * z[j, 0]
                m[j, nx] = edge[j, nx - 1] * z[j, nx - 1]
                if j < last:
                    for i in range(nx):
                        n[j + 1, i] -= gy[j + 1, i] * (z[j + 1, i] - z[j, i])
                a = ax[j]
                south = ay[j] * cos_f[j]
                north = ay[j] * cos_f[j + 1]
                for i in range(nx):
                    z[j, i] -= a * (m[j, i + 1] - m[j, i]) + (
                        north * n[j + 1, i] - south * n[j, i]
                    )
                if track:
                    for i in range(nx):
                        if z[j, i] > zmax[j, i]:
                            zmax[j, i] = z[j, i]
                        if np.isnan(arrival[j, i]) and abs(z[j, i]) > threshold:
                            arrival[j, i] = t
