"""The sea surface a source lifts on a propagation grid."""

from collections.abc import Sequence

import numpy as np

from tsunami.domain import Grid
from tsunami.source import Subfault, deformation, horizontal_uplift, kajiura_filter
from tsunami.source.geo import Array

# Degrees of sea around a source's subfaults on which its uplift is computed.
# Okada's displacement falls below a millimetre within this for the faults
# catalogued, and the Kajiura filter needs room for the water depth.
MARGIN = 2.0

DEGREE = 111.2e3


def surface(
    grid: Grid, faults: Sequence[Subfault], around: Sequence[Subfault] = ()
) -> Array:
    """Return the sea-surface uplift the subfaults lift on the grid.

    Deformation, the horizontal term and the Kajiura filter run on the part
    of the grid within MARGIN degrees of the subfaults in `around`, the
    faults themselves when it is empty, plus their half size; the rest of
    the domain starts flat. Every step is linear in slip, so on one window
    the uplift of a sum of sources is the sum of their uplifts.
    """
    rows, cols = window(grid, around or faults)
    sub_lon, sub_lat = grid.lon[cols], grid.lat[rows]
    depth = np.maximum(grid.depth[rows, cols], 0.0)
    seafloor = deformation(faults, sub_lon, sub_lat)
    uplift = kajiura_filter(
        horizontal_uplift(seafloor, depth, sub_lon, sub_lat), depth, sub_lon, sub_lat
    )
    out = np.zeros_like(grid.depth)
    out[rows, cols] = uplift
    return out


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
