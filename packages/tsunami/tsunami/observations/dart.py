"""Read NDBC DART bottom-pressure records.

NDBC publishes each buoy's year as a text file of water-column height, from
2003 on. A buoy reports every 15 minutes (type 1), every minute while an
event triggers it (type 2) and every 15 s for some minutes after (type 3).
Gaps hold 9999.000, and a triggered instant may appear twice: as a type 1
gap and as a type 2 value.
"""

import gzip
from pathlib import Path

import numpy as np

from tsunami.observations.series import Series

GAP = 9999.0


def dart_url(station: str, year: int) -> str:
    """Return the address of a buoy's historical file for one year."""
    return f"https://www.ndbc.noaa.gov/data/historical/dart/{station}t{year}.txt.gz"


def read_dart(path: Path) -> Series:
    """Read a DART file, gzipped or plain, as water-column height in metres.

    Where an instant appears more than once, the finest measurement type
    wins.
    """
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt") as text:
        rows = np.loadtxt(text, comments="#", ndmin=2)
    rows = rows[rows[:, 7] != GAP]
    stamps = rows[:, :6].astype(np.int64)
    time = np.array(
        [
            f"{y:04d}-{mo:02d}-{d:02d}T{h:02d}:{mi:02d}:{s:02d}"
            for y, mo, d, h, mi, s in stamps
        ],
        dtype="datetime64[s]",
    )
    order = np.lexsort((-rows[:, 6], time))
    time, height = time[order], rows[order, 7]
    first = np.concatenate(([True], time[1:] != time[:-1]))
    return Series(time=time[first], height=height[first])
