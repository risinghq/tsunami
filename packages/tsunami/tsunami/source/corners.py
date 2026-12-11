"""Subfault tables that place each rectangle by a corner of its top edge.

The DHN's Okada code (`def_oka.f`) and the papers that use it give each
subfault by the corner where its top edge starts, walking along strike, and
the depth of that edge. The rectangle runs one length along strike from the
corner and one width down dip.
"""

import csv
import math
from pathlib import Path

from tsunami.source.geo import displace
from tsunami.source.subfault import Subfault

COLUMNS = (
    "lon",
    "lat",
    "top_depth_km",
    "length_km",
    "width_km",
    "strike",
    "dip",
    "rake",
    "slip_m",
)


def read_corners(path: Path) -> list[Subfault]:
    """Return the subfaults of a corner table, one per row.

    The file is CSV with the COLUMNS header. Lines starting with # are notes,
    such as the paper the table comes from.
    """
    with path.open(newline="") as file:
        lines = [line for line in file if not line.startswith("#")]
    rows = list(csv.DictReader(lines))
    if not rows or tuple(rows[0]) != COLUMNS:
        raise ValueError(f"{path} needs the header {','.join(COLUMNS)}")
    return [_subfault({k: float(v) for k, v in row.items()}) for row in rows]


def _subfault(row: dict[str, float]) -> Subfault:
    length, width = 1e3 * row["length_km"], 1e3 * row["width_km"]
    strike, dip = math.radians(row["strike"]), math.radians(row["dip"])
    along = 0.5 * length
    # Down dip is to the right of strike, at strike + 90 degrees.
    across = 0.5 * width * math.cos(dip)
    east = along * math.sin(strike) + across * math.cos(strike)
    north = along * math.cos(strike) - across * math.sin(strike)
    lon, lat = displace(row["lon"], row["lat"], east, north)
    return Subfault(
        lon=lon,
        lat=lat,
        depth=1e3 * row["top_depth_km"] + 0.5 * width * math.sin(dip),
        strike=row["strike"],
        dip=row["dip"],
        rake=row["rake"],
        length=length,
        width=width,
        slip=row["slip_m"],
    )
