"""The sea surface a source lifts on a propagation grid."""

from collections.abc import Sequence

import numpy as np

from tsunami.domain import Grid
from tsunami.source import Subfault, deformation, horizontal_uplift, kajiura_filter
from tsunami.source.geo import Array

# Degrees of sea around a subfault on which its uplift is computed. Okada's
# displacement falls below a millimetre within this for the faults
# catalogued, and the Kajiura filter needs room for the water depth.
MARGIN = 2.0

DEGREE = 111.2e3


def surface(grid: Grid, faults: Sequence[Subfault]) -> Array:
    """Return the sea-surface uplift the subfaults lift on the grid.

    Each subfault's deformation, horizontal term and Kajiura filter run on
    its own window, MARGIN degrees plus its half size around it, and the
    source's uplift is their sum; the rest of the domain starts flat. A
    Green's function is then one term of the sum, and its synthetic equals a
    run of the source.
    """
    out = np.zeros_like(grid.depth)
    for fault in faults:
        if fault.slip == 0.0:
            continue
        rows, cols = window(grid, [fault])
        part, moved = _lift(grid, fault, rows, cols)
        out[rows, cols] += kajiura_filter(moved, part.depth, part.lon, part.lat)
    return out


def seafloor(grid: Grid, faults: Sequence[Subfault]) -> tuple[Grid, Array]:
    """Return the window around the subfaults and the seafloor uplift on it.

    The uplift is the sum of each subfault's Okada vertical motion plus the
    horizontal term on its own window, as `surface` sums them before the
    filter: what a GeoClaw dtopo file holds.
    """
    rows, cols = window(grid, faults)
    part = Grid(lon=grid.lon[cols], lat=grid.lat[rows], depth=grid.depth[rows, cols])
    out = np.zeros_like(part.depth)
    for fault in faults:
        if fault.slip == 0.0:
            continue
        own_rows, own_cols = window(grid, [fault])
        _, moved = _lift(grid, fault, own_rows, own_cols)
        out[
            own_rows.start - rows.start : own_rows.stop - rows.start,
            own_cols.start - cols.start : own_cols.stop - cols.start,
        ] += moved
    return part, out


def _lift(
    grid: Grid, fault: Subfault, rows: slice, cols: slice
) -> tuple[Grid, Array]:
    # The window's grid, with land at zero depth, and the seafloor uplift on it.
    lon, lat = grid.lon[cols], grid.lat[rows]
    depth = np.maximum(grid.depth[rows, cols], 0.0)
    displacement = deformation([fault], lon, lat)
    moved = horizontal_uplift(displacement, depth, lon, lat)
    return Grid(lon=lon, lat=lat, depth=depth), moved


def window(grid: Grid, faults: Sequence[Subfault]) -> tuple[slice, slice]:
    """Return the rows and columns within MARGIN of the subfaults."""
    reach = MARGIN + max(max(f.length, f.width) for f in faults) / (2 * DEGREE)
    lon = np.array([f.lon for f in faults])
    lat = np.array([f.lat for f in faults])
    cols = _span(grid.lon, lon.min() - reach, lon.max() + reach)
    rows = _span(grid.lat, lat.min() - reach, lat.max() + reach)
    return rows, cols


def _span(axis: Array, low: float, high: float) -> slice:
    inside = np.flatnonzero((axis >= low) & (axis <= high))
    return slice(int(inside[0]), int(inside[-1]) + 1)
