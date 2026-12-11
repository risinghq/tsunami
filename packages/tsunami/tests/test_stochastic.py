import math

import numpy as np

from tsunami.source.geo import displace, offsets
from tsunami.source.plane import plane
from tsunami.source.scaling import RIGIDITY
from tsunami.stochastic import _separations, karhunen_loeve

# A 300 km by 100 km thrust dipping 15 degrees north-east of a trench
# striking 330, in 20 km by 10 km cells.
ALONG, DOWN = 15, 10
FAULTS = plane(-77.0, -14.0, 5e3, 330.0, 15.0, 90.0, 20e3, 10e3, ALONG, DOWN)
LENGTH, WIDTH = 300e3, 100e3
MOMENT = RIGIDITY * LENGTH * WIDTH * 5.0


def test_a_plane_starts_at_its_corner_and_dips_to_the_right_of_strike() -> None:
    assert len(FAULTS) == ALONG * DOWN
    lon = np.array([f.lon for f in FAULTS])
    lat = np.array([f.lat for f in FAULTS])
    east, north = offsets(lon, lat, -77.0, -14.0)
    # Distance along strike and horizontally down dip from the corner.
    strike, dip = math.radians(330.0), math.radians(15.0)
    along = east * math.sin(strike) + north * math.cos(strike)
    across = east * math.cos(strike) - north * math.sin(strike)
    index = np.arange(ALONG * DOWN)
    a, d = index // DOWN, index % DOWN
    np.testing.assert_allclose(along, (a + 0.5) * 20e3, atol=200.0)
    np.testing.assert_allclose(across, (d + 0.5) * 10e3 * math.cos(dip), atol=200.0)
    depth = np.array([f.depth for f in FAULTS])
    np.testing.assert_allclose(depth, 5e3 + (d + 0.5) * 10e3 * math.sin(dip))
    assert {f.slip for f in FAULTS} == {0.0}


def test_slip_carries_the_moment_and_vanishes_toward_the_deep_edge() -> None:
    expansion = karhunen_loeve(FAULTS, LENGTH, WIDTH)
    area = np.array([f.length * f.width for f in FAULTS])
    rng = np.random.default_rng(3)
    for _ in range(5):
        slip = expansion.sample(rng, MOMENT)
        assert slip.min() > 0.0
        np.testing.assert_allclose(RIGIDITY * area @ slip, MOMENT, rtol=1e-12)

    flat = expansion.slip(np.zeros(20), MOMENT).reshape(ALONG, DOWN)
    # With no random terms every column down dip has the same shape, and
    # the deepest row carries the least.
    np.testing.assert_allclose(flat, flat[:1].repeat(ALONG, axis=0))
    assert np.all(np.diff(flat[0]) <= 0.0)
    assert flat[0, -1] < 0.6 * flat[0, 0]


def test_log_slip_correlates_farther_along_strike_than_down_dip() -> None:
    expansion = karhunen_loeve(FAULTS, LENGTH, WIDTH)
    rng = np.random.default_rng(11)
    terms = expansion.values.size
    field = np.log(
        np.array([expansion.sample(rng, MOMENT, terms) for _ in range(4000)])
        / expansion.taper
    ).reshape(-1, ALONG, DOWN)
    centre = field[:, 7, 4]
    along = np.corrcoef(centre, field[:, 8, 4])[0, 1]
    down = np.corrcoef(centre, field[:, 7, 5])[0, 1]
    # Correlation lengths of 120 km along strike and 40 km down dip, over
    # 20 km and 10 km steps, give exp(-1/6) = 0.85 against exp(-1/4) = 0.78.
    # Leaving out the largest mode lowers both, to about 0.75 and 0.64.
    assert along > down + 0.05
    assert down > 0.5
    assert along < 0.85


def test_down_dip_distance_follows_a_fault_that_steepens_with_depth() -> None:
    # Five 10 km rows at 10 degrees, then five at 30 degrees from the bottom
    # edge of the first, as a slab or a USGS finite fault bends.
    shallow = plane(-77.0, -14.0, 5e3, 0.0, 10.0, 90.0, 20e3, 10e3, 1, 5)
    edge = displace(-77.0, -14.0, 50e3 * math.cos(math.radians(10.0)), 0.0)
    top = 5e3 + 50e3 * math.sin(math.radians(10.0))
    deep = plane(*edge, top, 0.0, 30.0, 90.0, 20e3, 10e3, 1, 5)
    along, down = _separations(shallow + deep)
    # Centres of the first and last rows lie 90 km apart down the fault.
    np.testing.assert_allclose(down[0, -1], 90e3, rtol=0.02)
    np.testing.assert_allclose(np.diag(down, 1), 10e3, rtol=0.02)
    assert along.max() < 0.05 * down.max()
