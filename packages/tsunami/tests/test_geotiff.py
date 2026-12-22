from pathlib import Path

import numpy as np
import pytest

from tsunami.inundation.geotiff import read_geotiff, write_geotiff

DATA = Path(__file__).parent / "data" / "geotiff"


def _ascii_grid(path: Path) -> tuple[dict[str, float], np.ndarray]:
    lines = path.read_text().splitlines()
    header = {k: float(v) for k, v in (line.split() for line in lines[:5])}
    values = np.array([[float(x) for x in line.split()] for line in lines[5:]])
    return header, values


@pytest.mark.parametrize(
    "name",
    [
        # Little-endian, 16x16 tiles, Deflate, floating-point predictor.
        "glo30-tiled.tif",
        # Big-endian, 7-row strips, uncompressed: the last strip is short.
        "glo30-strips.tif",
    ],
)
def test_read_geotiff_matches_gdal(name: str) -> None:
    # The fixtures are a 20 x 18 crop of Copernicus GLO-30 tile S13 W077 that
    # gdal_translate rewrote. glo30.asc is GDAL's own reading of them.
    header, values = _ascii_grid(DATA / "glo30.asc")
    grid = read_geotiff(DATA / name)

    step = header["cellsize"]
    lon = header["xllcorner"] + (np.arange(header["ncols"]) + 0.5) * step
    lat = header["yllcorner"] + (np.arange(header["nrows"]) + 0.5) * step
    np.testing.assert_allclose(grid.lon, lon, atol=1e-9)
    np.testing.assert_allclose(grid.lat, lat, atol=1e-9)
    np.testing.assert_array_equal(-grid.depth, values[::-1])


def test_read_geotiff_reads_zstd_and_leaves_missing_pixels_nan() -> None:
    # GDAL wrote the same crop with ZSTD and its first pixel, the north-west
    # corner, set to the file's nodata value.
    _, values = _ascii_grid(DATA / "glo30.asc")
    values[0, 0] = np.nan
    grid = read_geotiff(DATA / "glo30-zstd.tif")
    np.testing.assert_array_equal(-grid.depth, values[::-1])


@pytest.mark.parametrize("width", [3, 4])
def test_write_geotiff_reads_back(tmp_path: Path, width: int) -> None:
    lon = -77.2 + np.arange(width) / 3600
    lat = -12.1 + np.arange(5) / 3600
    values = np.arange(5.0 * width).reshape(5, width) / 4
    values[1, 2] = np.nan

    write_geotiff(tmp_path / "out.tif", lon, lat, values)

    grid = read_geotiff(tmp_path / "out.tif")
    np.testing.assert_allclose(grid.lon, lon, atol=1e-9)
    np.testing.assert_allclose(grid.lat, lat, atol=1e-9)
    np.testing.assert_array_equal(-grid.depth, values)


def test_read_geotiff_refuses_other_files(tmp_path: Path) -> None:
    text = tmp_path / "not.tif"
    text.write_bytes(b"GIF89a")
    with pytest.raises(ValueError, match="not a classic TIFF"):
        read_geotiff(text)
