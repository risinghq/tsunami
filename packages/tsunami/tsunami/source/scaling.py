"""A single rectangle sized from the moment magnitude alone."""

import math
from collections.abc import Callable

from tsunami.source.subfault import Subfault

# A law from the moment magnitude to a rupture's length and width in metres.
Scaling = Callable[[float], tuple[float, float]]

# The rigidity the DHN fault-plane step assumes.
RIGIDITY = 4.0e10


def moment(mw: float) -> float:
    """Seismic moment in N m (Hanks and Kanamori 1979)."""
    return 10 ** (1.5 * mw + 9.1)


def papazachos(mw: float) -> tuple[float, float]:
    """Rupture length and width in metres for a subduction thrust.

    Papazachos, B. C. et al. (2004). Global relations between seismic fault
    parameters and moment magnitude of earthquakes. Bull. Geol. Soc. Greece,
    36, 1482-1489.
    """
    return 1e3 * 10 ** (0.55 * mw - 2.19), 1e3 * 10 ** (0.31 * mw - 0.63)


def strasser(mw: float) -> tuple[float, float]:
    """Rupture length and width in metres for a plate-interface thrust.

    Strasser, F. O. et al. (2010). Scaling of the source dimensions of
    interface and intraslab subduction-zone earthquakes with moment magnitude.
    Seismol. Res. Lett., 81, 941-950. The coefficients are the ones Geoscience
    Australia's rptha code uses.
    """
    return 1e3 * 10 ** (0.585 * mw - 2.477), 1e3 * 10 ** (0.351 * mw - 0.882)


def scaling_rectangle(
    mw: float,
    lon: float,
    lat: float,
    depth: float,
    strike: float,
    dip: float,
    rake: float,
    *,
    scaling: Scaling = papazachos,
    rigidity: float = RIGIDITY,
    min_top_depth: float = 1000.0,
) -> Subfault:
    """Return the uniform-slip rectangle centred on a hypocentre.

    The slip carries the magnitude's whole moment. When the rectangle would
    rise above `min_top_depth`, it moves down dip-wise until its top edge sits
    there, so a shallow hypocentre does not put the fault through the seafloor.
    """
    length, width = scaling(mw)
    half_height = 0.5 * width * math.sin(math.radians(dip))
    return Subfault(
        lon=lon,
        lat=lat,
        depth=max(depth, min_top_depth + half_height),
        strike=strike,
        dip=dip,
        rake=rake,
        length=length,
        width=width,
        slip=moment(mw) / (rigidity * length * width),
    )
