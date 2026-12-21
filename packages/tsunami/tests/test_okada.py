import math

import numpy as np
import pytest

from tsdhn.legacy.deform import compute_deform_grid
from tsunami.source import Subfault, deformation, okada
from tsunami.source.geo import displace

# Okada (1985) Table 2, case 2: d = 4, dip = 70, L = 3, W = 2, x = 2, y = 3,
# nu = 0.25, unit dislocation. Values are (ux, uy, uz) in his frame.
TABLE_2 = [
    pytest.param(0.0, 1.0, 0.0, (-8.689e-3, -4.298e-3, -2.747e-3), id="strike"),
    pytest.param(90.0, 1.0, 0.0, (-4.682e-3, -3.527e-2, -3.564e-2), id="dip"),
    pytest.param(0.0, 0.0, 1.0, (-2.660e-4, 1.056e-2, 3.214e-3), id="tensile"),
]


@pytest.mark.parametrize(("rake", "slip", "opening", "expected"), TABLE_2)
def test_matches_okada_table_2(
    rake: float, slip: float, opening: float, expected: tuple[float, ...]
) -> None:
    length, width, bottom, dip = 3.0, 2.0, 4.0, 70.0
    sd, cd = math.sin(math.radians(dip)), math.cos(math.radians(dip))
    fault = Subfault(
        lon=0.0,
        lat=0.0,
        depth=bottom - 0.5 * width * sd,
        strike=0.0,
        dip=dip,
        rake=rake,
        length=length,
        width=width,
        slip=slip,
        opening=opening,
    )
    # Strike 0 makes Okada's x north and his y west.
    along, across = 2.0 - 0.5 * length, 3.0 - 0.5 * width * cd
    u = okada(fault, np.array([-across]), np.array([along]))

    got = (u.north[0], -u.east[0], u.up[0])
    np.testing.assert_allclose(got, expected, rtol=2e-3)


def _grid(n: int, spacing: float) -> tuple[np.ndarray, np.ndarray]:
    axis = spacing * (np.arange(n) - n / 2)
    return np.meshgrid(axis, axis)


def test_vertical_fault_is_the_limit_of_a_steep_one() -> None:
    east, north = _grid(41, 2_000.0)
    faults = [
        Subfault(0.0, 0.0, 15_000.0, 30.0, dip, 90.0, 40_000.0, 20_000.0, 2.0)
        for dip in (90.0, 89.9999)
    ]
    vertical, steep = (okada(fault, east, north) for fault in faults)

    for a, b in [(vertical.east, steep.east), (vertical.up, steep.up)]:
        np.testing.assert_allclose(a, b, atol=1e-5 * np.abs(b).max())


def test_uplift_matches_the_legacy_deform_grid() -> None:
    # compute_deform_grid puts (i0, j0) at the top edge's corner where the
    # strike starts. Its i runs east and j north in steps of its fixed _DX.
    spacing = 7412.9951096
    vp, vs = 4.82e3, 2.78e3
    poisson = (vp * vp - 2 * vs * vs) / (2 * (vp * vp - vs * vs))
    n, i0, j0 = 60, 25, 40
    length, width, strike, dip, rake, slip, top = (
        200e3,
        100e3,
        330.0,
        20.0,
        75.0,
        5.0,
        5e3,
    )
    legacy = compute_deform_grid(
        i0, j0, slip, length, width, strike, dip, rake, top, 1, n, 1, n
    )

    s, c = math.sin(math.radians(strike)), math.cos(math.radians(strike))
    half_across = 0.5 * width * math.cos(math.radians(dip))
    centre_east = 0.5 * length * s + half_across * c
    centre_north = 0.5 * length * c - half_across * s
    fault = Subfault(
        0.0,
        0.0,
        top + 0.5 * width * math.sin(math.radians(dip)),
        strike,
        dip,
        rake,
        length,
        width,
        slip,
    )
    index = np.arange(n, dtype=np.float64)
    i, j = np.meshgrid(index, index, indexing="ij")
    east = spacing * (i - i0) - centre_east
    north = spacing * (j - j0) - centre_north
    up = okada(fault, east, north, poisson=poisson).up

    np.testing.assert_allclose(up, legacy, atol=1e-3 * np.abs(legacy).max())


def test_deformation_sums_its_subfaults() -> None:
    # Each subfault works in a flat frame at its own centre. Away from the
    # equator two centres' norths differ, so the halves only match the whole
    # to about 0.1%. At the equator they agree.
    lon = np.linspace(-74.0, -71.0, 61)
    lat = np.linspace(-1.5, 1.5, 61)
    strike, dip, length = 310.0, 18.0, 120e3
    whole = Subfault(-72.5, 0.0, 25e3, strike, dip, 80.0, length, 60e3, 3.0)

    halves = []
    for sign in (-1.0, 1.0):
        along = sign * 0.25 * length
        east = along * math.sin(math.radians(strike))
        north = along * math.cos(math.radians(strike))
        half_lon, half_lat = displace(whole.lon, whole.lat, east, north)
        halves.append(
            Subfault(half_lon, half_lat, 25e3, strike, dip, 80.0, length / 2, 60e3, 3.0)
        )

    one = deformation([whole], lon, lat)
    two = deformation(halves, lon, lat)

    assert one.up.shape == (61, 61)
    np.testing.assert_allclose(two.up, one.up, atol=1e-3 * np.abs(one.up).max())
