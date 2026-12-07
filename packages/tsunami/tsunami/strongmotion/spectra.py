"""Response spectra: the peak response of damped oscillators to a record.

An oscillator of period T and damping ratio ζ obeys
ü + 2ζωu̇ + ω²u = -a(t), with ω = 2π/T and a the ground acceleration. The
pseudo-spectral acceleration is PSA(T) = ω² max|u|. Between two samples
the ground acceleration is taken as a straight line, for which the
oscillator's step has an exact solution (Nigam and Jennings 1969). That step
is a linear recursion, so it runs as a second-order digital filter.

The peak is read at the samples, so a period only a few samples long would
miss it: at 50 samples/s the 0.05 s oscillator comes out 15 % low. Before a
short period the record is resampled, band-limited, to at least RESOLUTION
samples per period, which is what pyrotd's frequency-domain method does.
"""

import math

import numpy as np
from scipy import linalg, signal

from tsunami.source.geo import Array

DAMPING = 0.05
PERIODS = np.geomspace(0.02, 8.0, 61)
ANGLES = np.radians(np.arange(180))
RESOLUTION = 20


def response(
    acceleration: Array, step: float, period: float, damping: float = DAMPING
) -> Array:
    """Return the relative displacement in m of the oscillator, sample by sample.

    The oscillator starts at rest.
    """
    omega = 2.0 * np.pi / period
    scaled = np.zeros((4, 4))
    scaled[:2, :2] = (
        np.array([[0.0, 1.0], [-(omega**2), -2.0 * damping * omega]]) * step
    )
    scaled[:2, 2] = np.array([0.0, -1.0]) * step
    scaled[2, 3] = 1.0
    exact = linalg.expm(scaled)
    phi, held, ramp = exact[:2, :2], exact[:2, 2], exact[:2, 3]
    # x[k+1] = phi x[k] + (held - ramp) a[k] + ramp a[k+1]. Shifting the state
    # by ramp a[k] leaves a recursion in a[k] alone, which ss2tf turns into a
    # filter. A leading zero sample keeps the shifted state at rest.
    numerator, denominator = signal.ss2tf(
        phi,
        (phi @ ramp + held - ramp)[:, None],
        np.array([[1.0, 0.0]]),
        np.array([[ramp[0]]]),
    )
    driven = np.concatenate(([0.0], acceleration))
    return np.asarray(signal.lfilter(numerator[0], denominator, driven)[1:])


def spectrum(
    acceleration: Array,
    step: float,
    periods: Array = PERIODS,
    damping: float = DAMPING,
) -> Array:
    """Return the pseudo-spectral acceleration in m/s² at each period."""
    return np.array(
        [
            (2.0 * np.pi / period) ** 2
            * np.abs(
                response(*refined(acceleration, step, period), period, damping)
            ).max()
            for period in periods
        ]
    )


def refined(acceleration: Array, step: float, period: float) -> tuple[Array, float]:
    """Return the record and its step, resampled to RESOLUTION samples a period."""
    factor = math.ceil(RESOLUTION * step / period)
    if factor <= 1:
        return acceleration, step
    return np.asarray(signal.resample_poly(acceleration, factor, 1)), step / factor


def rotated(first: Array, second: Array, percentile: float = 50.0) -> float:
    """Return a percentile over azimuth of the peak of two rotated components.

    For each angle from 0° to 179°, the series first cos θ + second sin θ
    has a peak. RotD50 is the median of those peaks (Boore 2010,
    doi:10.1785/0120090400), and it does not depend on how the sensor was
    oriented.
    """
    rotation = np.column_stack((np.cos(ANGLES), np.sin(ANGLES)))
    peaks = np.abs(rotation @ np.vstack((first, second))).max(axis=1)
    return float(np.percentile(peaks, percentile))


def rotd50(
    north: Array,
    east: Array,
    step: float,
    periods: Array = PERIODS,
    damping: float = DAMPING,
) -> Array:
    """Return the RotD50 pseudo-spectral acceleration in m/s² at each period."""
    return np.array(
        [
            (2.0 * np.pi / period) ** 2
            * rotated(
                response(*refined(north, step, period), period, damping),
                response(*refined(east, step, period), period, damping),
            )
            for period in periods
        ]
    )
