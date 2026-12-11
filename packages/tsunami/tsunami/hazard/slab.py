"""Lay the zone's subfaults on the Slab2 interface: python -m tsunami.hazard.slab.

Hayes, G. P., Moore, G. L., Portner, D. E., Hearne, M., Flamme, H., Furtney,
M. and Smoczyk, G. M. (2018). Slab2, a comprehensive subduction zone geometry
model. Science, 362(6410), 58-61. doi:10.1126/science.aat4723

The input is the South America depth grid, sam_slab2_dep_02.23.18.grd, from
the Slab2 release on ScienceBase (doi:10.5066/F7PV6JNV). Each along-strike
column of the zone starts at the trench edge in zone.py and steps down the slab
surface: every subfault spans 10 km of slab, and its dip is the slope between
its upper and lower edges. The output is the table zone.py reads.
"""

import argparse
import csv
import math
from pathlib import Path

import h5py
import numpy as np

from tsunami.hazard.zone import (
    ALONG,
    CELL_LENGTH,
    CELL_WIDTH,
    DOWN,
    ORIGIN,
    SLAB,
    STRIKE,
)
from tsunami.source.geo import Array, displace

# How far down dip each column's depth profile reaches, and its sampling.
REACH = np.arange(0.0, 260e3, 1e3)
# Slab2 stops short of the trench in places. The slope of its first 20 km of
# profile carries it up to there.
LEAD = 20


class Slab:
    """The Slab2 interface depth, in metres positive down, at any point."""

    def __init__(self, path: Path) -> None:
        with h5py.File(path) as f:
            self.xs, self.ys, self.zs = f["x"][:], f["y"][:], f["z"][:]

    def depth(self, lon: float, lat: float) -> float:
        """Bilinear depth on the grid, NaN where the grid has no slab."""
        x = (lon % 360.0 - self.xs[0]) / (self.xs[1] - self.xs[0])
        y = (lat - self.ys[0]) / (self.ys[1] - self.ys[0])
        i, j = math.floor(y), math.floor(x)
        fy, fx = y - i, x - j
        cell = self.zs[i : i + 2, j : j + 2].astype(float)
        if np.isnan(cell).any():
            return math.nan
        top = cell[0, 0] * (1 - fx) + cell[0, 1] * fx
        bottom = cell[1, 0] * (1 - fx) + cell[1, 1] * fx
        return -1e3 * float(top * (1 - fy) + bottom * fy)


def lay(slab: Slab) -> list[tuple[float, float, float, float]]:
    """Return lon, lat, centre depth and dip of the zone's subfaults in order."""
    s, c = math.sin(math.radians(STRIKE)), math.cos(math.radians(STRIKE))
    cells = []
    for a in range(ALONG):
        x = (a + 0.5) * CELL_LENGTH
        lon0, lat0 = displace(*ORIGIN, x * s, x * c)
        profile = _profile(slab, lon0, lat0, a)
        r, z = 0.0, float(profile[0])
        for _ in range(DOWN):
            h = _step(profile, r, z)
            bottom = float(np.interp(r + h, REACH, profile))
            middle = r + 0.5 * h
            lon, lat = displace(lon0, lat0, middle * c, -middle * s)
            dip = math.degrees(math.atan2(bottom - z, h))
            cells.append((lon, lat, 0.5 * (z + bottom), dip))
            r, z = r + h, bottom
    return cells


def _profile(slab: Slab, lon0: float, lat0: float, column: int) -> Array:
    """The slab depth every REACH step down dip from a column's trench point."""
    s, c = math.sin(math.radians(STRIKE)), math.cos(math.radians(STRIKE))
    profile = np.array(
        [slab.depth(*displace(lon0, lat0, r * c, -r * s)) for r in REACH]
    )
    known = np.flatnonzero(~np.isnan(profile))
    if known.size == 0:
        raise ValueError(f"no slab under column {column}")
    first = known[0]
    rise = profile[first + LEAD] - profile[first]
    slope = rise / (REACH[first + LEAD] - REACH[first])
    profile[:first] = profile[first] - slope * (REACH[first] - REACH[:first])
    if np.isnan(profile).any():
        raise ValueError(f"the slab ends inside column {column}")
    return profile


def _step(profile: Array, r: float, z: float) -> float:
    """The horizontal step from r that spans one CELL_WIDTH of slab."""
    h = CELL_WIDTH * math.cos(math.radians(15.0))
    for _ in range(20):
        rise = float(np.interp(r + h, REACH, profile)) - z
        h = math.sqrt(max(CELL_WIDTH**2 - rise**2, 1.0))
    return h


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m tsunami.hazard.slab")
    parser.add_argument("grid", type=Path, help="sam_slab2_dep_02.23.18.grd")
    parser.add_argument("--out", type=Path, default=SLAB)
    args = parser.parse_args(argv)
    with args.out.open("w", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["lon", "lat", "depth_m", "dip"])
        for lon, lat, depth, dip in lay(Slab(args.grid)):
            writer.writerow([f"{lon:.5f}", f"{lat:.5f}", f"{depth:.0f}", f"{dip:.2f}"])


if __name__ == "__main__":
    main()
