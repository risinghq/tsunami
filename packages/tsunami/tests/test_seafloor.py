import numpy as np

from tsunami.source import Displacement, horizontal_uplift, kajiura_filter
from tsunami.source.geo import EARTH_RADIUS


def _axes(n: int) -> tuple[np.ndarray, np.ndarray]:
    return np.linspace(0.0, 2.0, n), np.linspace(-1.0, 1.0, n)


def test_horizontal_motion_over_a_slope_lifts_the_water() -> None:
    lon, lat = _axes(41)
    y = EARTH_RADIUS * np.radians(lat)[:, None] * np.ones((1, lon.size))
    x = EARTH_RADIUS * np.cos(np.radians(lat))[:, None] * np.radians(lon)[None, :]
    ones = np.ones((lat.size, lon.size))

    northward = Displacement(east=0 * ones, north=2.0 * ones, up=0.5 * ones)
    eastward = Displacement(east=3.0 * ones, north=0 * ones, up=0.5 * ones)

    np.testing.assert_allclose(
        horizontal_uplift(northward, 1000.0 + 0.01 * y, lon, lat), 0.5 + 0.02
    )
    np.testing.assert_allclose(
        horizontal_uplift(eastward, 1000.0 - 0.02 * x, lon, lat), 0.5 - 0.06
    )


def test_kajiura_damps_each_wavelength_by_the_local_depth() -> None:
    lon, lat = _axes(201)
    x = EARTH_RADIUS * np.cos(np.radians(lat.mean())) * np.radians(lon)
    k = 2 * np.pi / 40e3
    uplift = np.tile(np.cos(k * x), (lat.size, 1))
    # Depth grows by row from land to 6 km.
    depth = np.tile(np.linspace(-500.0, 6000.0, lat.size)[:, None], (1, lon.size))

    surface = kajiura_filter(uplift, depth, lon, lat)

    interior = slice(50, 151)
    for row in (10, 60, 100, 150):
        expected = uplift[row, interior] / np.cosh(k * max(depth[row, 0], 0.0))
        np.testing.assert_allclose(surface[row, interior], expected, atol=0.01)
    land = depth[:, 0] <= 0
    np.testing.assert_allclose(surface[land], uplift[land], atol=1e-9)
