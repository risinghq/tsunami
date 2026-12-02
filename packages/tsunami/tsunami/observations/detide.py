"""Remove the tide from a sea-level record by harmonic least squares."""

import numpy as np

from tsunami.observations.series import Series
from tsunami.source.geo import Array

# Periods in hours of the constituents a fit may use, largest first at a
# typical Pacific gauge; M4 is the shallow-water overtide of M2.
CONSTITUENTS: dict[str, float] = {
    "M2": 12.4206012,
    "K1": 23.93447213,
    "S2": 12.0,
    "O1": 25.81933871,
    "N2": 12.65834751,
    "P1": 24.06589,
    "K2": 11.96723606,
    "Q1": 26.868350,
    "M4": 6.210300601,
}


def resolvable(span: float) -> list[str]:
    """Return the constituents a record of span seconds separates.

    Two constituents separate when their frequencies differ by at least one
    cycle over the record (the Rayleigh criterion). A constituent too close
    to a larger one already chosen is left out, and the larger one absorbs it.
    """
    chosen: list[str] = []
    for name, hours in CONSTITUENTS.items():
        frequency = 1 / (3600 * hours)
        if all(
            abs(frequency - 1 / (3600 * CONSTITUENTS[c])) * span >= 1 for c in chosen
        ):
            chosen.append(name)
    return chosen


def detide(
    series: Series, exclude: tuple[np.datetime64, np.datetime64] | None = None
) -> Series:
    """Return the record minus a fitted mean, trend and tide.

    The samples from exclude's start to its end stay out of the fit, so the
    tsunami does not bend the tide fitted under it; the result still covers
    them.
    """
    seconds = series.seconds_since(series.time[0])
    fit = np.ones(seconds.shape, dtype=bool)
    if exclude is not None:
        fit = (series.time < exclude[0]) | (series.time > exclude[1])
    span = float(seconds[fit].max() - seconds[fit].min())
    design = _design(seconds, resolvable(span))
    coefficients, *_ = np.linalg.lstsq(design[fit], series.height[fit], rcond=None)
    return Series(time=series.time, height=series.height - design @ coefficients)


def _design(seconds: Array, names: list[str]) -> Array:
    middle = 0.5 * (seconds.min() + seconds.max())
    columns = [np.ones_like(seconds), (seconds - middle) / 86400.0]
    for name in names:
        phase = 2 * np.pi * seconds / (3600 * CONSTITUENTS[name])
        columns += [np.cos(phase), np.sin(phase)]
    return np.column_stack(columns)
