"""A planar fault cut into a grid of equal subfaults."""

import math

from tsunami.source.geo import displace
from tsunami.source.subfault import Subfault


def plane(
    lon: float,
    lat: float,
    top_depth: float,
    strike: float,
    dip: float,
    rake: float,
    cell_length: float,
    cell_width: float,
    along: int,
    down: int,
) -> list[Subfault]:
    """Return along x down subfaults of zero slip on one plane.

    (lon, lat) is the corner where the upper edge starts, so the plane runs
    from it in the strike direction and dips to the strike's right. The list
    runs down dip first: subfault `a * down + d` is cell a along strike and d
    down dip.
    """
    sin_dip, cos_dip = math.sin(math.radians(dip)), math.cos(math.radians(dip))
    sin_strike = math.sin(math.radians(strike))
    cos_strike = math.cos(math.radians(strike))
    faults = []
    for a in range(along):
        x = (a + 0.5) * cell_length
        for d in range(down):
            y = (d + 0.5) * cell_width
            # The dip direction is the strike turned 90 degrees clockwise.
            east = x * sin_strike + y * cos_dip * cos_strike
            north = x * cos_strike - y * cos_dip * sin_strike
            centre_lon, centre_lat = displace(lon, lat, east, north)
            faults.append(
                Subfault(
                    lon=centre_lon,
                    lat=centre_lat,
                    depth=top_depth + y * sin_dip,
                    strike=strike,
                    dip=dip,
                    rake=rake,
                    length=cell_length,
                    width=cell_width,
                    slip=0.0,
                )
            )
    return faults
