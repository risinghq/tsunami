import csv
import math
from pathlib import Path

import h5py
import numpy as np
import pytest

from tsunami.hazard.slab import main
from tsunami.hazard.zone import ALONG, CELL_WIDTH, DOWN, ORIGIN, STRIKE

DIP = 15.0
TRENCH = 5.0  # km
EARTH = 6_371.0  # km


def plane(path: Path, gap: float = 10.0) -> Path:
    """Write a Slab2-style grid of a plane dipping DIP down from the trench.

    The trench runs through the zone's ORIGIN along STRIKE. The grid holds no
    slab within gap km of the trench, as Slab2 stops short of it in places.
    Longitudes run 0 to 360 and depth is negative km, as in Slab2.
    """
    lon = np.arange(-81.5, -73.0, 0.05)
    lat = np.arange(-15.5, -7.5, 0.05)
    grid_lon, grid_lat = np.meshgrid(lon, lat)
    east = np.radians(grid_lon - ORIGIN[0]) * EARTH * np.cos(np.radians(grid_lat))
    north = np.radians(grid_lat - ORIGIN[1]) * EARTH
    s, c = math.sin(math.radians(STRIKE)), math.cos(math.radians(STRIKE))
    down = east * c - north * s
    depth = TRENCH + math.tan(math.radians(DIP)) * down
    z = np.where(down >= gap, -depth, np.nan)
    with h5py.File(path, "w") as f:
        f["x"] = lon + 360.0
        f["y"] = lat
        f["z"] = z.astype(np.float32)
    return path


def test_the_zone_follows_the_slab_down_dip_from_the_trench(tmp_path: Path) -> None:
    out = tmp_path / "slab.csv"
    main([str(plane(tmp_path / "plane.grd")), "--out", str(out)])

    with out.open() as file:
        rows = list(csv.DictReader(file))
    assert len(rows) == ALONG * DOWN
    dips = np.array([float(r["dip"]) for r in rows])
    assert np.abs(dips - DIP).max() < 0.5
    depths = np.array([float(r["depth_m"]) for r in rows]).reshape(ALONG, DOWN)
    # The first cell's centre lies half a cell of slab below the trench,
    # which the profile reaches by extending the slab past its gap. Filling
    # the gap flat would put it near 9 km. The fixture's flat-earth plane
    # drifts a few hundred metres from the trench along the zone.
    rise = CELL_WIDTH * math.sin(math.radians(DIP))
    assert depths[:, 0] == pytest.approx(1e3 * TRENCH + rise / 2, rel=0.1)
    assert np.diff(depths, axis=1) == pytest.approx(rise, rel=0.03)


def test_a_grid_without_slab_under_the_zone_is_refused(tmp_path: Path) -> None:
    out = tmp_path / "slab.csv"
    empty = plane(tmp_path / "plane.grd", gap=1e4)
    with pytest.raises(ValueError, match="no slab under column 0"):
        main([str(empty), "--out", str(out)])
