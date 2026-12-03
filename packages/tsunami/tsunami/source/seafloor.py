"""Turn seafloor displacement into the initial sea-surface elevation.

Both functions work on a longitude-latitude grid: `lon` and `lat` are its
axes and every field has shape (len(lat), len(lon)). `depth` is water depth in
metres, positive below sea level.
"""

import math

import numpy as np

from tsunami.source.geo import EARTH_RADIUS, Array
from tsunami.source.okada import Displacement


def horizontal_uplift(
    displacement: Displacement, depth: Array, lon: Array, lat: Array
) -> Array:
    """Vertical motion plus the uplift of a sloping seafloor moved sideways.

    Tanioka, Y. and Satake, K. (1996). Tsunami generation by horizontal
    displacement of ocean bottom. Geophys. Res. Lett., 23(8), 861-864. A
    point of a slope that moves horizontally by (ue, un) raises the water
    above a fixed point by ue dH/dx + un dH/dy.
    """
    lat_radians = np.radians(np.asarray(lat, dtype=np.float64))
    lon_radians = np.radians(np.asarray(lon, dtype=np.float64))
    d_north = np.gradient(depth, EARTH_RADIUS * lat_radians, axis=0)
    d_east = np.gradient(depth, lon_radians, axis=1) / (
        EARTH_RADIUS * np.cos(lat_radians)[:, None]
    )
    return displacement.up + displacement.east * d_east + displacement.north * d_north


def kajiura_filter(
    uplift: Array, depth: Array, lon: Array, lat: Array, levels: int = 32
) -> Array:
    """Smooth seafloor uplift into the sea-surface elevation it lifts.

    Kajiura, K. (1963). The leading wave of a tsunami. Bull. Earthq. Res.
    Inst., 41, 535-571. Over water of depth h the surface follows the seafloor
    filtered by 1/cosh(k h). For a depth that varies, the field is filtered at
    `levels` depths spanning the grid's and each cell interpolates between
    the two levels around its own depth. Cells on land keep their uplift. The
    grid is zero-padded so the transform does not wrap: the filter's reach
    falls by e^-15 over ten depths.
    """
    water = np.clip(depth, 0.0, None)
    top = float(water.max())
    if top == 0.0:
        return np.array(uplift, dtype=np.float64)

    ny, nx = uplift.shape
    dx = (
        EARTH_RADIUS
        * np.cos(np.radians(np.mean(lat)))
        * np.radians(abs(float(lon[1] - lon[0])))
    )
    dy = EARTH_RADIUS * np.radians(abs(float(lat[1] - lat[0])))
    padded = (
        _fast_length(ny + math.ceil(10 * top / dy)),
        _fast_length(nx + math.ceil(10 * top / dx)),
    )
    kx = 2 * np.pi * np.fft.rfftfreq(padded[1], dx)
    ky = 2 * np.pi * np.fft.fftfreq(padded[0], dy)
    k = np.hypot(ky[:, None], kx[None, :])
    spectrum = np.fft.rfft2(uplift, s=padded)

    # Level l lies at depth l * spacing. A cell's weight on a level falls
    # linearly from 1 at its own depth to 0 a level away, so each cell blends
    # the two levels around it and a level no cell is near is never filtered.
    spacing = top / (levels - 1)
    position = water / spacing
    out = np.zeros(uplift.shape)
    step = np.exp(-k * spacing)
    decay = np.ones_like(k)
    for level in range(levels):
        weight = np.clip(1.0 - np.abs(position - level), 0.0, None)
        if weight.any():
            # decay is e^-kh at this level's depth h, and
            # 1/cosh(kh) = 2 e^-kh / (1 + e^-2kh) does not overflow.
            damping = 2 * decay / (1 + decay * decay)
            filtered = np.fft.irfft2(spectrum * damping, s=padded)
            out += weight * filtered[:ny, :nx]
        decay *= step
    return out


def _fast_length(n: int) -> int:
    # The least length from n up whose only prime factors are 2, 3 and 5,
    # which pocketfft transforms several times faster than a large prime.
    while True:
        rest = n
        for prime in (2, 3, 5):
            while rest % prime == 0:
                rest //= prime
        if rest == 1:
            return n
        n += 1
