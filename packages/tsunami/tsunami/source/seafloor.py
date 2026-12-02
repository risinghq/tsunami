"""Turn seafloor displacement into the initial sea-surface elevation.

Both functions work on a longitude-latitude grid: `lon` and `lat` are its
axes and every field has shape (len(lat), len(lon)). `depth` is water depth in
metres, positive below sea level.
"""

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
    grid is zero-padded to twice its size so the transform does not wrap.
    """
    ny, nx = uplift.shape
    dx = (
        EARTH_RADIUS
        * np.cos(np.radians(np.mean(lat)))
        * np.radians(abs(float(lon[1] - lon[0])))
    )
    dy = EARTH_RADIUS * np.radians(abs(float(lat[1] - lat[0])))
    kx = 2 * np.pi * np.fft.rfftfreq(2 * nx, dx)
    ky = 2 * np.pi * np.fft.fftfreq(2 * ny, dy)
    k = np.hypot(ky[:, None], kx[None, :])
    spectrum = np.fft.rfft2(uplift, s=(2 * ny, 2 * nx))

    water = np.clip(depth, 0.0, None)
    reference = np.linspace(0.0, float(water.max()), levels)
    filtered = np.stack(
        [
            np.fft.irfft2(spectrum / np.cosh(k * h), s=(2 * ny, 2 * nx))[:ny, :nx]
            for h in reference
        ]
    )
    if reference[-1] == 0.0:
        return np.asarray(filtered[0])

    position = water / reference[-1] * (levels - 1)
    below = np.minimum(np.floor(position).astype(int), levels - 2)
    fraction = position - below
    rows, cols = np.indices(uplift.shape)
    return np.asarray(
        (1 - fraction) * filtered[below, rows, cols]
        + fraction * filtered[below + 1, rows, cols]
    )
