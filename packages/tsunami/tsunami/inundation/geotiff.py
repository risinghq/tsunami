"""Read and write single-band float32 GeoTIFFs, such as a Copernicus tile.

Copernicus GLO-30 (https://registry.opendata.aws/copernicus-dem/) ships one
tile per degree as a cloud-optimised GeoTIFF: 1 arc-second float32, Deflate
with the floating-point predictor, 1024-pixel tiles. DeltaDTM's tiles share its
lattice and use ZSTD. This reader covers what such files use and refuses the
rest: classic TIFF (not BigTIFF) of either byte order, strips or tiles, no
compression, Deflate or ZSTD, predictor 1 or 3, and a georeference by
ModelPixelScale and ModelTiepoint. Only the first image is read. The overviews
after it are skipped.

`write_geotiff` writes a grid for a GIS: one Deflate strip on WGS 84 degrees.
"""

import struct
import zlib
from compression import zstd
from pathlib import Path

import numpy as np
import numpy.typing as npt

from tsunami.domain import Grid
from tsunami.source.geo import Array

_Bytes = npt.NDArray[np.uint8]
_Float32 = npt.NDArray[np.float32]

# A tag, the struct code of its type and its values.
_Field = tuple[int, str, tuple[float, ...] | bytes]

_HEADER_SIZE = 8

_WIDTH, _LENGTH = 256, 257
_BITS, _COMPRESSION, _SAMPLES, _FORMAT = 258, 259, 277, 339
_STRIP_OFFSETS, _ROWS_PER_STRIP, _STRIP_BYTES = 273, 278, 279
_TILE_WIDTH, _TILE_LENGTH, _TILE_OFFSETS, _TILE_BYTES = 322, 323, 324, 325
_PREDICTOR = 317
_PIXEL_SCALE, _TIEPOINT, _GEOKEYS = 33550, 33922, 34735
_PHOTOMETRIC = 262

# GDAL writes the value that marks a missing pixel here, as text.
_NODATA = 42113

# GTRasterTypeGeoKey: 1 puts the tiepoint at a pixel's corner, 2 at its centre.
_RASTER_TYPE, _PIXEL_IS_POINT = 1025, 2

# TIFF field types and their struct codes.
_TYPES = {1: "B", 2: "s", 3: "H", 4: "I", 11: "f", 12: "d", 16: "Q"}

_DEFLATE = (8, 32946)
_ZSTD = 50000
_FLOATING_POINT = 3

# Version 1.1.0 and three keys: geographic coordinates (GTModelType 2), pixels
# as areas (GTRasterType 1) and EPSG:4326 (GeodeticCRS).
_WGS84 = (1, 1, 1, 3, 1024, 0, 1, 2, _RASTER_TYPE, 0, 1, 1, 2048, 0, 1, 4326)


def read_geotiff(path: Path) -> Grid:
    """Return the file's elevations, in metres up, as a Grid of depth.

    The axes hold pixel centres and increase. GeoTIFF's first row is the
    northernmost, so the rows come back flipped. Missing pixels are NaN.
    """
    data = path.read_bytes()
    order = {b"II": "<", b"MM": ">"}.get(data[:2])
    if order is None or struct.unpack(order + "H", data[2:4])[0] != 42:
        raise ValueError(f"{path} is not a classic TIFF")
    tags = _directory(data, order, struct.unpack(order + "I", data[4:8])[0])
    width, length = int(tags[_WIDTH][0]), int(tags[_LENGTH][0])
    _check(tags, path)
    values = _pixels(data, order, tags, width, length)
    lon, lat = _axes(tags, width, length)
    depth = -values[::-1].astype(np.float64)
    if _NODATA in tags:
        depth[depth == -tags[_NODATA][0]] = np.nan
    return Grid(lon=lon, lat=lat[::-1], depth=depth)


def write_geotiff(path: Path, lon: Array, lat: Array, values: Array) -> None:
    """Write values, rows ordered south to north as lat is, as float32.

    lon and lat are evenly spaced cell centres in degrees. NaN marks a missing
    cell.
    """
    length, width = values.shape
    dx = float(lon[-1] - lon[0]) / (width - 1)
    dy = float(lat[-1] - lat[0]) / (length - 1)
    corner = (0.0, 0.0, 0.0, float(lon[0]) - dx / 2, float(lat[-1]) + dy / 2, 0.0)
    strip = zlib.compress(values[::-1].astype("<f4").tobytes())
    # TIFF wants the tags in increasing order.
    fields: list[_Field] = [
        (_WIDTH, "I", (width,)),
        (_LENGTH, "I", (length,)),
        (_BITS, "H", (32,)),
        (_COMPRESSION, "H", (_DEFLATE[0],)),
        (_PHOTOMETRIC, "H", (1,)),
        (_STRIP_OFFSETS, "I", (_HEADER_SIZE,)),
        (_SAMPLES, "H", (1,)),
        (_ROWS_PER_STRIP, "I", (length,)),
        (_STRIP_BYTES, "I", (len(strip),)),
        (_FORMAT, "H", (3,)),
        (_PIXEL_SCALE, "d", (dx, dy, 0.0)),
        (_TIEPOINT, "d", corner),
        (_GEOKEYS, "H", _WGS84),
        (_NODATA, "s", b"nan\0"),
    ]
    path.write_bytes(_file(strip, fields))


def _file(strip: bytes, fields: list[_Field]) -> bytes:
    """Return the header, the strip, the fields too long for an entry and the entries."""
    kinds = {code: kind for kind, code in _TYPES.items()}
    body = bytearray(strip)
    entries = b""
    for tag, code, value in fields:
        packed = (
            value
            if isinstance(value, bytes)
            else struct.pack(f"<{len(value)}{code}", *value)
        )
        if len(packed) > 4:
            _pad(body)
            at = _HEADER_SIZE + len(body)
            body += packed
            packed = struct.pack("<I", at)
        entries += struct.pack("<HHI4s", tag, kinds[code], len(value), packed)
    _pad(body)
    header = struct.pack("<2sHI", b"II", 42, _HEADER_SIZE + len(body))
    count, no_next = struct.pack("<H", len(fields)), struct.pack("<I", 0)
    return header + bytes(body) + count + entries + no_next


def _pad(body: bytearray) -> None:
    # TIFF offsets are even.
    body += b"\0" * (len(body) % 2)


def _directory(data: bytes, order: str, offset: int) -> dict[int, tuple[float, ...]]:
    (count,) = struct.unpack_from(order + "H", data, offset)
    tags: dict[int, tuple[float, ...]] = {}
    for i in range(count):
        tag, kind, n, field = struct.unpack_from(
            order + "HHI4s", data, offset + 2 + 12 * i
        )
        code = _TYPES.get(kind)
        if code is None or (code == "s" and tag != _NODATA):
            continue
        size = struct.calcsize(code) * n
        if size > 4:
            (start,) = struct.unpack(order + "I", field)
            field = data[start : start + size]
        if code == "s":
            tags[tag] = (float(field[:n].rstrip(b"\0 ")),)
            continue
        tags[tag] = struct.unpack_from(f"{order}{n}{code}", field)
    return tags


def _check(tags: dict[int, tuple[float, ...]], path: Path) -> None:
    samples = tags.get(_SAMPLES, (1,))[0]
    bits = tags.get(_BITS, (1,))[0]
    kind = tags.get(_FORMAT, (1,))[0]
    if (samples, bits, kind) != (1, 32, 3):
        raise ValueError(f"{path} is not single-band float32")
    if tags.get(_COMPRESSION, (1,))[0] not in (1, *_DEFLATE, _ZSTD):
        raise ValueError(f"{path} uses a compression other than Deflate or ZSTD")
    if tags.get(_PREDICTOR, (1,))[0] not in (1, _FLOATING_POINT):
        raise ValueError(f"{path} uses a predictor other than floating point")


def _pixels(
    data: bytes,
    order: str,
    tags: dict[int, tuple[float, ...]],
    width: int,
    length: int,
) -> _Float32:
    if _TILE_OFFSETS in tags:
        block_width, block_length = (
            int(tags[_TILE_WIDTH][0]),
            int(tags[_TILE_LENGTH][0]),
        )
        offsets, counts = tags[_TILE_OFFSETS], tags[_TILE_BYTES]
    else:
        block_width = width
        block_length = int(tags.get(_ROWS_PER_STRIP, (length,))[0])
        offsets, counts = tags[_STRIP_OFFSETS], tags[_STRIP_BYTES]
    compression = tags.get(_COMPRESSION, (1,))[0]
    predicted = tags.get(_PREDICTOR, (1,))[0] == _FLOATING_POINT
    across = -(-width // block_width)
    out = np.empty((length, width), dtype=np.float32)
    for index, (offset, count) in enumerate(zip(offsets, counts, strict=True)):
        raw = data[int(offset) : int(offset) + int(count)]
        if compression in _DEFLATE:
            raw = zlib.decompress(raw)
        elif compression == _ZSTD:
            raw = zstd.decompress(raw)
        rows = len(raw) // (4 * block_width)
        pixels = np.frombuffer(raw, np.uint8)[: rows * 4 * block_width]
        block = _decode(pixels, rows, block_width, predicted=predicted, order=order)
        top, left = (index // across) * block_length, (index % across) * block_width
        height, span = min(rows, length - top), min(block_width, width - left)
        out[top : top + height, left : left + span] = block[:height, :span]
    return out


def _decode(
    raw: _Bytes, rows: int, width: int, *, predicted: bool, order: str
) -> _Float32:
    if not predicted:
        return raw.view(np.dtype(order + "f4")).reshape(rows, width)
    # TIFF Technical Note 3: each row holds the bytes of its samples split
    # into planes, most significant first, then differenced byte by byte.
    planes = np.cumsum(raw.reshape(rows, 4 * width), axis=1, dtype=np.uint8)
    samples = planes.reshape(rows, 4, width).transpose(0, 2, 1).copy()
    return samples.view(np.dtype(">f4")).reshape(rows, width)


def _axes(
    tags: dict[int, tuple[float, ...]], width: int, length: int
) -> tuple[Array, Array]:
    if _PIXEL_SCALE not in tags or _TIEPOINT not in tags:
        raise ValueError("the file has no pixel scale and tiepoint")
    dx, dy = tags[_PIXEL_SCALE][:2]
    i, j, _, x, y, _ = tags[_TIEPOINT][:6]
    centre = 0.0 if _raster_type(tags) == _PIXEL_IS_POINT else 0.5
    lon = x + (np.arange(width, dtype=np.float64) - i + centre) * dx
    lat = y - (np.arange(length, dtype=np.float64) - j + centre) * dy
    return lon.astype(np.float64), lat.astype(np.float64)


def _raster_type(tags: dict[int, tuple[float, ...]]) -> int:
    keys = tags.get(_GEOKEYS, ())
    for at in range(4, len(keys) - 3, 4):
        if keys[at] == _RASTER_TYPE and keys[at + 1] == 0:
            return int(keys[at + 3])
    return 1
