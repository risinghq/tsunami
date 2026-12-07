import math

import pytest

from tsunami.strongmotion.regime import regime, slab_depth


@pytest.mark.parametrize(
    ("lon", "lat", "km"),
    [
        # Slab2's own nodes, read off sam_slab2_dep_02.23.18.grd.
        (-77.0, -12.0, 59.4148),
        (-71.5, -16.4, 104.4959),
        (-73.2, -3.8, 529.5163),
    ],
)
def test_slab_depth_follows_slab2(lon: float, lat: float, km: float) -> None:
    assert slab_depth(lon, lat) == pytest.approx(km * 1e3, abs=1.0)


def test_slab_depth_between_nodes_is_bilinear() -> None:
    corners = [slab_depth(-77.0 + dx, -12.0 + dy) for dx in (0, 0.1) for dy in (0, 0.1)]
    assert slab_depth(-76.95, -11.95) == pytest.approx(sum(corners) / 4)


def test_no_slab_west_of_the_trench() -> None:
    assert math.isnan(slab_depth(-81.5, -12.0))


def test_outside_the_table_raises() -> None:
    with pytest.raises(ValueError, match="no slab table"):
        slab_depth(-60.0, -12.0)


@pytest.mark.parametrize(
    ("lon", "lat", "depth", "expected"),
    [
        # IGP 20260847: 15 km over a slab 98 km down.
        (-75.77, -7.98, 15e3, "crustal"),
        # IGP 20260830: 17 km off Ica, on a slab 14 km down.
        (-75.89, -15.3, 17e3, "interface"),
        # Below Arequipa on a slab 104 km down: too deep for the interface.
        (-71.5, -16.4, 110e3, "slab"),
        # Outer rise, no slab.
        (-81.5, -12.0, 10e3, "crustal"),
    ],
)
def test_regime(lon: float, lat: float, depth: float, expected: str) -> None:
    assert regime(lon, lat, depth) == expected
