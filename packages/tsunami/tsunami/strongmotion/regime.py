"""Tell which tectonic regime an earthquake under Peru belongs to.

The rule compares the hypocentre with the top of the subducting Nazca slab, as
Garcia et al. (2012) do for ShakeMap: an event well above the slab is crustal,
one on the slab and shallow enough to lie on the locked interface is interface,
and the rest are within the slab. Where there is no slab, as west of the trench,
an event is crustal. The 15 km band and the 60 km deepest interface are this
module's choice for the Peruvian margin.

The slab top comes from Slab2 (Hayes et al. 2018), cut to Peru at 0.1° by
`scripts/slab2_peru.py` into `slab2_peru.npz`.
"""

from functools import cache
from pathlib import Path

import numpy as np

from tsunami.strongmotion.gmpe import Regime

TABLE = Path(__file__).with_name("slab2_peru.npz")
BAND = 15e3
DEEPEST_INTERFACE = 60e3


def regime(lon: float, lat: float, depth: float) -> Regime:
    """Return the regime of an event at lon, lat and depth in metres."""
    slab = slab_depth(lon, lat)
    if np.isnan(slab) or depth < slab - BAND:
        return "crustal"
    if depth <= slab + BAND and depth <= DEEPEST_INTERFACE:
        return "interface"
    return "slab"


def slab_depth(lon: float, lat: float) -> float:
    """Return the depth of the slab top in metres, NaN where there is none.

    Raises ValueError outside the table, which spans 86-64° W and 24° S-4° N.
    """
    lons, lats, depth = _table()
    if not (lons[0] <= lon <= lons[-1] and lats[0] <= lat <= lats[-1]):
        raise ValueError(f"no slab table at {lon:g}, {lat:g}")
    i = min(int(np.searchsorted(lats, lat, side="right")) - 1, lats.size - 2)
    j = min(int(np.searchsorted(lons, lon, side="right")) - 1, lons.size - 2)
    u = (lon - lons[j]) / (lons[j + 1] - lons[j])
    v = (lat - lats[i]) / (lats[i + 1] - lats[i])
    corners = depth[i : i + 2, j : j + 2]
    weights = np.array([[(1 - u) * (1 - v), u * (1 - v)], [(1 - u) * v, u * v]])
    return float((corners * weights).sum()) * 1e3


@cache
def _table() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    with np.load(TABLE) as table:
        return table["lon"], table["lat"], table["depth"]
