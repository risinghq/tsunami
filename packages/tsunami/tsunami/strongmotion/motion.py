"""Peak and cumulative measures of one component of ground acceleration."""

from dataclasses import dataclass

import numpy as np
from scipy import integrate, signal

from tsunami.source.geo import Array

GRAVITY = 9.80665
HIGHPASS = 0.1
ORDER = 4


@dataclass(frozen=True)
class Motion:
    """The measures engineers and seismologists read off one component.

    `pga` is in m/s², `pgv` in m/s and `pgd` in m. `arias` is the Arias
    intensity in m/s, `cav` the cumulative absolute velocity in m/s and
    `duration` the seconds between 5 % and 95 % of the Arias intensity.
    """

    pga: float
    pgv: float
    pgd: float
    arias: float
    cav: float
    duration: float


def highpassed(acceleration: Array, step: float, corner: float = HIGHPASS) -> Array:
    """Return the acceleration high-passed at corner Hz, with its zero pads.

    The filter is a Butterworth run forward and back, so it shifts no phase,
    with order ORDER overall. Boore (2005, doi:10.1785/0120040160) shows that
    an acausal filter needs zero pads of 1.5 ORDER / corner seconds in all,
    and that the pads must stay on through integration, or the displacement
    gains a spurious long-period trend. The result is longer than the input.
    """
    half = int(np.ceil(0.75 * ORDER / corner / step))
    padded = np.pad(acceleration, half)
    sections = signal.butter(
        ORDER // 2, corner, "highpass", fs=1.0 / step, output="sos"
    )
    return np.asarray(signal.sosfiltfilt(sections, padded, padtype=None))


def motion(acceleration: Array, step: float, corner: float = HIGHPASS) -> Motion:
    """Measure one component, high-passed at corner Hz.

    The velocity and displacement come from integrating the padded, filtered
    acceleration. Every measure comes from that one filtered series, so they
    agree with each other; at the usual corners the filter changes PGA by
    well under 1 %.
    """
    filtered = highpassed(acceleration, step, corner)
    velocity = integrate.cumulative_trapezoid(filtered, dx=step, initial=0)
    displacement = integrate.cumulative_trapezoid(velocity, dx=step, initial=0)
    energy = integrate.cumulative_trapezoid(filtered**2, dx=step, initial=0)
    husid = energy / energy[-1]
    return Motion(
        pga=float(np.abs(filtered).max()),
        pgv=float(np.abs(velocity).max()),
        pgd=float(np.abs(displacement).max()),
        arias=float(np.pi / (2.0 * GRAVITY) * energy[-1]),
        cav=float(integrate.trapezoid(np.abs(filtered), dx=step)),
        duration=float(
            step * (np.searchsorted(husid, 0.95) - np.searchsorted(husid, 0.05))
        ),
    )
