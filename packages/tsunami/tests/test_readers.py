import math
from collections import Counter
from pathlib import Path

import numpy as np
import pytest

from tsunami.source import read_bodywave, read_corners, read_fsp
from tsunami.source.geo import offsets

DATA = Path(__file__).parent / "data"


def test_fsp_reads_every_segment_of_the_pisco_model() -> None:
    # USGS finite fault of the 2007 Pisco earthquake: three segments of 144,
    # 112 and 80 subfaults dipping 30, 20 and 6 degrees.
    subfaults = read_fsp(DATA / "pisco.fsp")

    assert Counter(s.dip for s in subfaults) == {30.0: 144, 20.0: 112, 6.0: 80}
    assert {s.strike for s in subfaults} == {318.0}
    assert {(s.length, s.width) for s in subfaults} == {(12e3, 10e3)}
    second = subfaults[144:256]
    # The header puts segment 2's top at 7.55 km. Its rows round to 9 m.
    assert min(s.top_depth for s in second) == pytest.approx(7550.0, abs=10.0)
    first = subfaults[0]
    assert (first.lon, first.lat, first.depth) == (-75.7682, -14.4052, 34e3)
    assert (first.slip, first.rake, first.rupture_time) == (0.0768, 101.5516, 112.0)


def test_fsp_takes_the_mechanism_when_rows_omit_it(tmp_path: Path) -> None:
    path = tmp_path / "single.fsp"
    path.write_text(
        "% Mech : STRK = 200  DIP = 15  RAKE = 90  Htop = 2.0 km\n"
        "% Invs : Dx = 20 km  Dz = 8 km\n"
        "% X,Y,Z coordinates in km; SLIP in cm\n"
        "% LAT LON X==EW Y==NS Z SLIP\n"
        "-20.0 -71.0 0.0 0.0 10.0 250.0\n"
    )

    (subfault,) = read_fsp(path)

    assert (subfault.strike, subfault.dip, subfault.rake) == (200.0, 15.0, 90.0)
    assert (subfault.length, subfault.width) == (20e3, 8e3)
    assert subfault.slip == pytest.approx(2.5)
    assert subfault.depth == 10e3
    assert subfault.rupture_time is None


def test_fsp_rejects_a_row_without_a_column_header(tmp_path: Path) -> None:
    path = tmp_path / "bad.fsp"
    path.write_text("% Mech : STRK = 200\n-20.0 -71.0 10.0 2.5\n")

    with pytest.raises(ValueError, match="before the column header"):
        read_fsp(path)


def test_bodywave_places_each_cell_on_the_fault_plane() -> None:
    subfaults = read_bodywave(DATA / "event.toml", DATA / "fort.37")
    assert len(subfaults) == 40

    # Layer 5 of the Arequipa structure holds 30 km: vs 3.9 km/s, 3.05 g/cm3.
    rigidity = 3050.0 * 3900.0**2
    # Cells come in fort.37 order. Cell (0, 0) is the hypocentre cell, and
    # (0, 60) is the deepest of its column.
    centre, deep = subfaults[-3], subfaults[-1]

    assert (centre.lon, centre.lat, centre.depth) == (-73.641, -16.265, 30e3)
    assert centre.rake == 58.23
    assert centre.slip == pytest.approx(54.66e18 / (rigidity * 30e3 * 30e3))

    sin_dip, cos_dip = math.sin(math.radians(21)), math.cos(math.radians(21))
    assert deep.depth == pytest.approx(30e3 + 60e3 * sin_dip)
    east, north = offsets(np.array([deep.lon]), np.array([deep.lat]), -73.641, -16.265)
    # Down dip is the strike turned clockwise: 309 + 90 = 39 degrees.
    assert (east[0], north[0]) == pytest.approx(
        (
            60e3 * cos_dip * math.sin(math.radians(39)),
            60e3 * cos_dip * math.cos(math.radians(39)),
        ),
        rel=1e-3,
    )
    assert {(s.length, s.width, s.strike, s.dip) for s in subfaults} == {
        (30e3, 30e3, 309.0, 21.0)
    }


def test_corner_tables_centre_each_rectangle_from_its_top_edge(
    tmp_path: Path,
) -> None:
    # def_oka's convention: a row gives the corner where the top edge starts,
    # the fault runs L along strike and W down dip, to the right of strike.
    path = tmp_path / "corners.csv"
    path.write_text(
        "# a cited source\n"
        "lon,lat,top_depth_km,length_km,width_km,strike,dip,rake,slip_m\n"
        "-77.0,-12.0,2,20,10,0,90,90,1.5\n"
        "-77.0,-12.0,5,40,20,90,30,60,3.0\n"
    )
    vertical, dipping = read_corners(path)

    cases = [
        # Strike north, vertical: the centre is half the length north.
        ("vertical", vertical, 0.0, 10e3, 2e3 + 5e3),
        # Strike east, dipping 30: half the length east, then down dip south.
        (
            "dipping",
            dipping,
            20e3,
            -10e3 * math.cos(math.radians(30)),
            5e3 + 10e3 * math.sin(math.radians(30)),
        ),
    ]
    for name, subfault, east, north, depth in cases:
        got_east, got_north = offsets(
            np.array([subfault.lon]), np.array([subfault.lat]), -77.0, -12.0
        )
        assert (got_east[0], got_north[0]) == pytest.approx((east, north), abs=5.0), (
            name
        )
        assert subfault.depth == pytest.approx(depth), name
    assert (dipping.length, dipping.width, dipping.slip, dipping.rake) == (
        40e3,
        20e3,
        3.0,
        60.0,
    )


def test_corner_tables_refuse_other_columns(tmp_path: Path) -> None:
    path = tmp_path / "corners.csv"
    path.write_text("lon,lat,depth_km\n-77,-12,5\n")

    with pytest.raises(ValueError, match="needs the header"):
        read_corners(path)
