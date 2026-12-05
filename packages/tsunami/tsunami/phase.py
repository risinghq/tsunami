"""The phase correction a far-field gauge needs from a rigid-earth model.

`propagate` carries every period at the long-wave speed sqrt(g h), over a
rigid floor and through incompressible water. The real ocean is slower. Water
compressed by its own weight slows every period alike, by g h / (4 a^2) with a
the sound speed: 0.44% over 4 km (Watada 2013). The floor also sags under the
wave's load, and the sag grows with the wavelength, so long periods slow most
(Tsai et al. 2013). A rigid-earth model therefore arrives early at a distant
gauge, by up to 15 minutes across the Pacific. Watada et al. (2014) correct the
synthetic after the run: each frequency is delayed by the travel time times the
fraction by which its speed was overestimated.
"""

import math

import numpy as np

from tsunami.propagation import GRAVITY
from tsunami.source.geo import Array

SOUND_SPEED = 1500.0
WATER_DENSITY = 1025.0
# PREM's lower crust (Dziewonski and Anderson 1981): vp 6.8 km/s, vs 3.9 km/s
# and 2900 kg/m^3. A long tsunami loads the crust and the mantle below it. A
# half-space of lower crust reproduces the elastic slowdown Abdolali et al.
# (2019) give for 1 to 3 hour periods.
SHEAR_MODULUS = 2900.0 * 3900.0**2
LAME_LAMBDA = 2900.0 * 6800.0**2 - 2 * SHEAR_MODULUS


def speed_ratio(
    period: Array | float,
    depth: float,
    *,
    elastic: bool = True,
    sound_speed: float = SOUND_SPEED,
    shear_modulus: float = SHEAR_MODULUS,
    lame_lambda: float = LAME_LAMBDA,
) -> Array:
    """Return the speed of a long wave of each period over sqrt(g depth).

    The ocean factor is 1 - g depth / (4 a^2): compressibility slows the wave
    by g depth / (2 a^2) and the static compression of the water column under
    gravity gives half of that back (Abdolali et al. 2019). With elastic, a
    load of wavenumber k on an elastic half-space sags the floor by
    rho g (lambda + 2 mu) / (2 mu (lambda + mu) k) of the elevation, which
    deepens the water the wave must fill and divides the speed by the square
    root of one plus that fraction. The change in the earth's gravity, which
    gives back a little of the elastic slowdown, is left out.
    """
    periods = np.asarray(period, dtype=np.float64)
    ocean = 1.0 - GRAVITY * depth / (4 * sound_speed**2)
    if not elastic:
        return np.full_like(periods, ocean)
    compliance = (lame_lambda + 2 * shear_modulus) / (
        2 * shear_modulus * (lame_lambda + shear_modulus)
    )
    omega = 2 * math.pi / periods
    rigid = math.sqrt(GRAVITY * depth)
    ratio = np.full_like(periods, ocean)
    # The sag depends on the wavenumber, which depends on the speed. The sag
    # is a few percent, so the fixed point settles in a few rounds.
    for _ in range(8):
        k = omega / (rigid * ratio)
        sag = WATER_DENSITY * GRAVITY * compliance / k
        ratio = ocean / np.sqrt(1.0 + sag)
    return ratio


def delay(
    time: Array,
    series: Array,
    travel: float,
    depth: float,
    *,
    elastic: bool = True,
    sound_speed: float = SOUND_SPEED,
    shear_modulus: float = SHEAR_MODULUS,
    lame_lambda: float = LAME_LAMBDA,
) -> Array:
    """Return a rigid-earth gauge series as the real earth would record it.

    time is uniform in seconds. travel is the seconds the wave took to reach
    the gauge in the run and depth the typical ocean depth along its path.
    Each frequency f is delayed by travel (1 / speed_ratio(1 / f) - 1), the
    time it loses over the path. The record is padded to twice its length so
    that nothing delayed past its end wraps to its start.
    """
    step = np.diff(time)
    if time.size < 2 or not np.allclose(step, step[0]):
        raise ValueError("time is not uniform")
    if series.shape != time.shape:
        raise ValueError(f"series has shape {series.shape}, expected {time.shape}")
    length = 2 * time.size
    spectrum = np.fft.rfft(series, length)
    frequency = np.fft.rfftfreq(length, float(step[0]))[1:]
    ratio = speed_ratio(
        1.0 / frequency,
        depth,
        elastic=elastic,
        sound_speed=sound_speed,
        shear_modulus=shear_modulus,
        lame_lambda=lame_lambda,
    )
    lost = travel * (1.0 / ratio - 1.0)
    spectrum[1:] *= np.exp(-2j * math.pi * frequency * lost)
    delayed: Array = np.fft.irfft(spectrum, length)[: time.size]
    return delayed
