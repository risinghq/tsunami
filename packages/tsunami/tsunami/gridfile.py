"""Write a grid as tidemap and the web app read it: 16-bit values and a header.

`NAME.u16` holds little-endian unsigned 16-bit values in rows from north to
south. `NAME.json` beside it gives the bounds of the cell centres, the shape,
and the scale that turns a value back into the grid's unit. NODATA marks a
cell with no value. `write_frames` writes a run's snapshots of the sea the
same way, one signed byte a cell.
"""

import json
from pathlib import Path

import numpy as np

from tsunami.source.geo import Array

NODATA = 65535


def write(stem: Path, lon: Array, lat: Array, values: Array, unit: str) -> None:
    """Write values, rows ordered south to north as lat is, under stem.

    Non-finite values become NODATA and negative ones zero.
    """
    finite = np.isfinite(values)
    top = float(values[finite].max()) if finite.any() else 0.0
    # The finest scale that keeps the largest value under NODATA.
    scale = top / (NODATA - 1) if top > 0.0 else 1.0
    quantised = np.full(values.shape, NODATA, dtype="<u2")
    quantised[finite] = np.rint(np.maximum(values[finite], 0.0) / scale)
    # Appended, not with_suffix: a stem such as psa0.2 holds a dot.
    stem.parent.joinpath(f"{stem.name}.u16").write_bytes(quantised[::-1].tobytes())
    header = {
        "west": float(lon[0]),
        "east": float(lon[-1]),
        "south": float(lat[0]),
        "north": float(lat[-1]),
        "width": int(lon.size),
        "height": int(lat.size),
        "scale": scale,
        "nodata": NODATA,
        "unit": unit,
        "order": "rows from north to south",
    }
    stem.parent.joinpath(f"{stem.name}.json").write_text(json.dumps(header) + "\n")


FRAME_NODATA = -128


def write_frames(
    stem: Path, lon: Array, lat: Array, time: Array, frames: Array, unit: str
) -> None:
    """Write signed frames, (frames, rows south to north, cols), under stem.

    `NAME.i8` holds one signed byte a cell, frame after frame, each in rows
    from north to south. A byte b stands for sign(b) * scale * (b / 127)**2:
    the square root spreads the bytes over the small waves far from the
    source instead of spending them on the metres over it. Non-finite cells
    are FRAME_NODATA.
    """
    finite = np.isfinite(frames)
    top = float(np.abs(frames[finite]).max()) if finite.any() else 0.0
    scale = top if top > 0.0 else 1.0
    coded = np.full(frames.shape, FRAME_NODATA, dtype="i1")
    values = frames[finite]
    coded[finite] = np.rint(np.sign(values) * np.sqrt(np.abs(values) / scale) * 127)
    stem.parent.joinpath(f"{stem.name}.i8").write_bytes(coded[:, ::-1].tobytes())
    header = {
        "west": float(lon[0]),
        "east": float(lon[-1]),
        "south": float(lat[0]),
        "north": float(lat[-1]),
        "width": int(lon.size),
        "height": int(lat.size),
        "count": int(frames.shape[0]),
        "time": [float(t) for t in time],
        "scale": scale,
        "encoding": "signed square root",
        "nodata": FRAME_NODATA,
        "unit": unit,
        "order": "frames in time, each in rows from north to south",
    }
    stem.parent.joinpath(f"{stem.name}.json").write_text(json.dumps(header) + "\n")
