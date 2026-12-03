from pathlib import Path

import h5py
import numpy as np


def pisco_ocean(path: Path) -> Path:
    """Write a half-degree ETOPO-style cut of the Pisco domain to path.

    4000 m of sea lie west of 71 W and land east of it, so Arica's gauge moves
    two cells west.
    """
    lon = np.arange(-89.75, -67.0, 0.5)
    lat = np.arange(-24.75, -7.0, 0.5)
    elevation = np.where(lon < -71.0, -4000, 500) * np.ones((lat.size, 1))
    with h5py.File(path, "w") as nc:
        nc["lon"] = lon
        nc["lat"] = lat
        nc["z"] = elevation.astype(np.int16)
    return path
