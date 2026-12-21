from pathlib import Path

import h5py
import numpy as np
import pytest

from tsunami.domain import Grid, coarsen, crop, read_elevation
from tsunami.gauges import Gauge, place


def _global(path: Path, variable: str) -> Path:
    # A one-degree stand-in for GEBCO's and ETOPO's layout: cell-centred lon
    # and lat axes, int16 elevation by row and column. Each cell's depth
    # encodes its own indices as 50 * column + row.
    lon = np.arange(-179.5, 180.0, 1.0)
    lat = np.arange(-89.5, 90.0, 1.0)
    col, row = np.meshgrid(np.arange(lon.size), np.arange(lat.size))
    with h5py.File(path, "w") as nc:
        nc["lon"] = lon
        nc["lat"] = lat
        nc[variable] = (-(50 * col + row)).astype(np.int16)
    return path


@pytest.fixture(scope="module")
def gebco(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return _global(tmp_path_factory.mktemp("gebco") / "gebco.nc", "elevation")


@pytest.mark.parametrize("west", [170.0, -190.0, 530.0])
@pytest.mark.parametrize("variable", ["elevation", "z"], ids=["gebco", "etopo"])
def test_a_cut_crosses_the_antimeridian_without_a_jump(
    variable: str, west: float, tmp_path: Path
) -> None:
    path = _global(tmp_path / "global.nc", variable)

    grid = read_elevation(path, west=west, east=-170.0, south=-10.0, north=10.0)

    np.testing.assert_allclose(grid.lon, west + np.arange(0.5, 20.0, 1.0))
    np.testing.assert_allclose(grid.lat, np.arange(-9.5, 10.0, 1.0))
    # Row 80 holds -9.5. Column 350 holds 170.5 and column 9 holds -170.5.
    assert grid.depth[0, 0] == 50 * 350 + 80
    assert grid.depth[0, -1] == 50 * 9 + 80
    assert grid.depth[-1, 9] == 50 * 359 + 99


def test_a_crop_gives_the_global_files_grid_inside_its_window(
    gebco: Path, tmp_path: Path
) -> None:
    # The crop runs from 150 E to 150 W, so its longitudes pass 180.
    crop(gebco, tmp_path / "pacific.nc", 150.0, -150.0, -30.0, 30.0)
    for west, east in ((160.0, 175.0), (170.0, -170.0), (-175.0, -160.0)):
        whole = read_elevation(gebco, west, east, -20.0, 20.0, step=2.0)
        part = read_elevation(
            tmp_path / "pacific.nc", west, east, -20.0, 20.0, step=2.0
        )
        np.testing.assert_array_equal(part.lon, whole.lon)
        np.testing.assert_array_equal(part.lat, whole.lat)
        np.testing.assert_array_equal(part.depth, whole.depth)
    with pytest.raises(ValueError, match="no column"):
        read_elevation(tmp_path / "pacific.nc", -80.0, -70.0, -20.0, -10.0)


def test_a_coarser_step_averages_whole_blocks(gebco: Path) -> None:
    grid = read_elevation(gebco, -80.0, -70.0, -20.0, -10.0, step=2.0)

    # Ten one-degree cells each way make five blocks of two.
    np.testing.assert_allclose(grid.lon, np.arange(-79.0, -70.0, 2.0))
    np.testing.assert_allclose(grid.lat, np.arange(-19.0, -10.0, 2.0))
    # Columns 100 and 101, rows 70 and 71.
    assert grid.depth[0, 0] == pytest.approx(50 * 100.5 + 70.5)
    with pytest.raises(ValueError, match="whole multiple"):
        read_elevation(gebco, -80.0, -70.0, -20.0, -10.0, step=1.5)


def test_an_empty_or_inverted_window_is_refused(gebco: Path) -> None:
    with pytest.raises(ValueError, match="above south"):
        read_elevation(gebco, -80.0, -70.0, -10.0, -20.0)
    with pytest.raises(ValueError, match="fewer than two rows"):
        read_elevation(gebco, -80.0, -70.0, 0.1, 0.9)


def test_a_file_without_elevation_is_refused(tmp_path: Path) -> None:
    path = _global(tmp_path / "other.nc", "sst")
    with pytest.raises(ValueError, match="none of the variables"):
        read_elevation(path, -80.0, -70.0, -20.0, -10.0)


def test_a_grid_needs_matching_evenly_spaced_increasing_axes() -> None:
    axis = np.arange(4.0)
    with pytest.raises(ValueError, match="expected"):
        Grid(lon=axis, lat=axis, depth=np.zeros((3, 4)))
    with pytest.raises(ValueError, match="evenly spaced"):
        Grid(lon=np.array([0.0, 1.0, 3.0, 4.0]), lat=axis, depth=np.zeros((4, 4)))
    with pytest.raises(ValueError, match="must increase"):
        Grid(lon=axis, lat=axis[::-1], depth=np.zeros((4, 4)))


def test_coarsen_refuses_a_factor_that_leaves_no_grid() -> None:
    axis = np.arange(4.0)
    grid = Grid(lon=axis, lat=axis, depth=np.ones((4, 4)))
    with pytest.raises(ValueError, match="at least 1"):
        coarsen(grid, 0)
    with pytest.raises(ValueError, match="fewer than two cells"):
        coarsen(grid, 3)


def _coast() -> Grid:
    # Sea in the west half and land from column 5 on, with lon east of 180.
    lon = np.arange(280.0, 290.0)
    lat = np.arange(-15.0, -5.0)
    depth = np.where(np.arange(lon.size) < 5, 100.0, -50.0) * np.ones((10, 1))
    return Grid(lon=lon, lat=lat, depth=depth)


def test_a_gauge_on_land_moves_to_the_nearest_sea_cell() -> None:
    grid = _coast()

    # 77.2 W is column 3 (283 E). 74.6 W is column 5, the first land cell,
    # 1.4 degrees east of column 4.
    at_sea = place(Gauge("sea", -77.2, -10.0), grid)
    harbour = place(Gauge("harbour", -74.6, -10.0), grid)

    assert (at_sea.row, at_sea.col) == (5, 3)
    assert (harbour.row, harbour.col) == (5, 4)
    assert harbour.depth == 100.0
    assert harbour.distance == pytest.approx(
        6.371e6 * np.radians(1.4) * np.cos(np.radians(10.0)), rel=1e-6
    )


def test_a_gauge_far_from_the_sea_or_the_grid_is_refused() -> None:
    grid = _coast()

    with pytest.raises(ValueError, match="no sea cell"):
        place(Gauge("inland", -71.0, -10.0), grid, search=2)
    with pytest.raises(ValueError, match="outside the grid"):
        place(Gauge("away", -60.0, -10.0), grid)
