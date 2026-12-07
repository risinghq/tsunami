"""Modified Mercalli intensity from peak ground acceleration.

Worden et al. (2012, doi:10.1785/0120110156) fit intensity to the log of
PGA in cm/s² along two lines meeting at intensity 4.22. USGS ShakeMap adds a
third, steeper line below intensity 2, which this module follows. Worden fit
the larger horizontal component; a model's geometric mean is about 1.1 times
smaller for PGA (Beyer and Bommer 2006, doi:10.1785/0120050151), so
`intensity` takes the larger component and `LARGER` converts to it.
"""

import numpy as np

from tsunami.source.geo import Array

LARGER = 1.1
# (c1, c2, upper bound of log10 PGA in cm/s²) for each segment, lowest first.
_SEGMENTS = ((1.71, 2.08, 0.14), (1.78, 1.55, 1.57), (-1.60, 3.70, np.inf))
CM = 0.01


def intensity(pga: Array) -> Array:
    """Return the intensity, from 1 to 10, for the larger PGA in m/s²."""
    log = np.log10(np.asarray(pga, dtype=float) / CM)
    lower = -np.inf
    mmi = np.full_like(log, np.nan)
    for c1, c2, upper in _SEGMENTS:
        inside = (log >= lower) & (log < upper)
        mmi[inside] = c1 + c2 * log[inside]
        lower = upper
    return np.clip(mmi, 1.0, 10.0)
