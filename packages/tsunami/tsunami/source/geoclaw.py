"""Seafloor uplift as a GeoClaw dtopo file, for inundation runs.

GeoClaw (https://www.clawpack.org/dtopo.html) reads dtopo_type 3: nine header
lines (mx, my, mt, xlower, ylower, t0, dx, dy, dt), then for each time my rows
of mx values running west to east, the northernmost row first. The formats
below are those of clawpack's own `DTopography.write`.
"""

from pathlib import Path

import numpy as np

from tsunami.source.geo import Array

# Spacing differences GeoClaw cannot represent, relative to the step.
_UNIFORM = 1e-6


def write_dtopo(path: Path, lon: Array, lat: Array, uplift: Array) -> Path:
    """Write a static seafloor uplift in metres as dtopo_type 3.

    `lon` and `lat` are uniform ascending axes and `uplift` has shape
    (len(lat), len(lon)), as `deformation` returns. The file holds one time,
    t0 = 0, so GeoClaw lifts the seafloor and the sea above it at the start.
    Pass the seafloor's uplift, with the horizontal term if wanted. GeoClaw
    moves the water with it, so a Kajiura-filtered surface does not belong
    here.
    """
    lon = np.asarray(lon, dtype=np.float64)
    lat = np.asarray(lat, dtype=np.float64)
    uplift = np.asarray(uplift, dtype=np.float64)
    if uplift.shape != (lat.size, lon.size):
        raise ValueError(
            f"uplift has shape {uplift.shape}, the axes {(lat.size, lon.size)}"
        )
    dx, dy = _step(lon, "lon"), _step(lat, "lat")
    header = (
        f"{lon.size:7d}       mx \n"
        f"{lat.size:7d}       my \n"
        f"{1:7d}       mt \n"
        f"{lon[0]:20.14e}   xlower\n"
        f"{lat[0]:20.14e}   ylower\n"
        f"{0.0:20.14e}   t0\n"
        f"{dx:20.14e}   dx\n"
        f"{dy:20.14e}   dy\n"
        f"{0.0:20.14e}   dt\n"
    )
    rows = "".join(
        "".join(f"{value:.3f} " for value in row) + "\n" for row in uplift[::-1]
    )
    path.write_text(header + rows)
    return path


def _step(axis: Array, name: str) -> float:
    if axis.size < 2:
        raise ValueError(f"{name} needs at least two points")
    steps = np.diff(axis)
    step = float(steps.mean())
    if step <= 0 or np.abs(steps - step).max() > _UNIFORM * step:
        raise ValueError(f"{name} is not uniform and ascending")
    return step
