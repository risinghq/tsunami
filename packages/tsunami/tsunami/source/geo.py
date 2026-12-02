"""Local flat-earth offsets around a point, in metres."""

import numpy as np
import numpy.typing as npt

type Array = npt.NDArray[np.float64]

# Mean Earth radius (IUGG). Over a few hundred kilometres the equirectangular
# offsets below differ from geodesic ones by much less than a subfault.
EARTH_RADIUS = 6_371_000.0


def offsets(
    lon: Array, lat: Array, lon0: float, lat0: float
) -> tuple[Array, Array]:
    """Return the east and north offsets of points from (lon0, lat0).

    The east offset uses the cosine of each point's own latitude, as GeoClaw's
    dtopotools does, and longitudes wrap across the antimeridian.
    """
    dlon = (lon - lon0 + 180.0) % 360.0 - 180.0
    east = EARTH_RADIUS * np.radians(dlon) * np.cos(np.radians(lat))
    north = EARTH_RADIUS * np.radians(lat - lat0)
    return east, north


def displace(lon0: float, lat0: float, east: float, north: float) -> tuple[float, float]:
    """Return the longitude and latitude east and north metres from a point."""
    lat = lat0 + np.degrees(north / EARTH_RADIUS)
    lon = lon0 + np.degrees(east / (EARTH_RADIUS * np.cos(np.radians(lat))))
    return float(lon), float(lat)
