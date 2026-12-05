"""Remove the tide from a sea-level record."""

import numpy as np

from tsunami.observations.series import Series
from tsunami.tide import fit


def detide(
    series: Series, exclude: tuple[np.datetime64, np.datetime64] | None = None
) -> Series:
    """Return the record minus a fitted mean, trend and tide.

    The samples from exclude's start to its end stay out of the fit, so the
    tsunami does not bend the tide fitted under it. The result still covers
    them.
    """
    keep = None
    if exclude is not None:
        keep = (series.time < exclude[0]) | (series.time > exclude[1])
    curve = fit(series, keep).curve(series.time)
    return Series(time=series.time, height=series.height - curve)
