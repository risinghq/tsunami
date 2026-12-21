"""The sea surface a source lifts on a propagation grid."""

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
import numpy.typing as npt

from tsunami.domain import Grid
from tsunami.source import Subfault, deformation, horizontal_uplift, kajiura_filter
from tsunami.source.geo import Array

# Degrees of sea around a subfault on which its uplift is computed at the
# grid's step and filtered. Okada's displacement falls below a millimetre
# within this for the faults catalogued, and the Kajiura filter needs room for
# the water depth.
MARGIN = 2.0

# Beyond MARGIN the uplift is a broad subsidence near 1e-5 of the slip that
# still holds an eighth of its volume, which a distant gauge records. It
# varies over hundreds of kilometres, so it is computed at the centres of
# blocks about this many metres across, and left unfiltered.
TAIL_BLOCK = 10e3

DEGREE = 111.2e3


def surface(grid: Grid, faults: Sequence[Subfault]) -> Array:
    """Return the sea-surface uplift the subfaults lift on the grid.

    Each subfault adds its uplift over the whole grid. Its own window spans
    MARGIN degrees plus its half size around it and gets the deformation,
    horizontal term and Kajiura filter at the grid's step. Outside the
    window it gets the tail on blocks. A Green's function is then one term
    of the sum, and its synthetic equals a run of the source.
    """
    rows, cols = slice(0, grid.depth.shape[0]), slice(0, grid.depth.shape[1])
    return _sum(grid, faults, rows, cols, filtered=True)


def seafloor(grid: Grid, faults: Sequence[Subfault]) -> tuple[Grid, Array]:
    """Return the window around the subfaults and the seafloor uplift on it.

    The uplift is the terms `surface` sums, before the filter: what a GeoClaw
    dtopo file holds.
    """
    rows, cols = window(grid, faults)
    part = Grid(lon=grid.lon[cols], lat=grid.lat[rows], depth=grid.depth[rows, cols])
    return part, _sum(grid, faults, rows, cols, filtered=False)


def window(grid: Grid, faults: Sequence[Subfault]) -> tuple[slice, slice]:
    """Return the rows and columns within MARGIN of the subfaults.

    The subfaults and the grid share one longitude convention.
    """
    reach = MARGIN + max(max(f.length, f.width) for f in faults) / (2 * DEGREE)
    lon = np.array([f.lon for f in faults])
    lat = np.array([f.lat for f in faults])
    cols = _span(grid.lon, lon.min() - reach, lon.max() + reach)
    rows = _span(grid.lat, lat.min() - reach, lat.max() + reach)
    return rows, cols


def _sum(
    grid: Grid, faults: Sequence[Subfault], rows: slice, cols: slice, *, filtered: bool
) -> Array:
    # The subfaults' uplift on rows and cols of the grid. Each own window
    # replaces the tail there with the uplift at the grid's step.
    blocks = _Blocks.of(grid)
    tail = np.zeros((blocks.lat.size, blocks.lon.size))
    out = np.zeros((rows.stop - rows.start, cols.stop - cols.start))
    for fault in faults:
        if fault.slip == 0.0:
            continue
        far = blocks.uplift(fault)
        tail += far
        own_rows, own_cols = window(grid, [fault])
        lon, lat = grid.lon[own_cols], grid.lat[own_rows]
        depth = np.maximum(grid.depth[own_rows, own_cols], 0.0)
        near = horizontal_uplift(deformation([fault], lon, lat), depth, lon, lat)
        if filtered:
            near = kajiura_filter(near, depth, lon, lat)
        out[
            own_rows.start - rows.start : own_rows.stop - rows.start,
            own_cols.start - cols.start : own_cols.stop - cols.start,
        ] += near - blocks.spread(far, own_rows, own_cols)
    return out + blocks.spread(tail, rows, cols)


@dataclass(frozen=True)
class _Blocks:
    """The grid averaged over square blocks of about TAIL_BLOCK.

    row and col give the block of each of the grid's rows and columns.
    """

    lon: Array
    lat: Array
    depth: Array
    row: npt.NDArray[np.intp]
    col: npt.NDArray[np.intp]

    @classmethod
    def of(cls, grid: Grid) -> _Blocks:
        ny, nx = grid.depth.shape
        # np.gradient needs two blocks along each axis.
        size = max(1, min(round(TAIL_BLOCK / (grid.dlat * DEGREE)), ny // 2, nx // 2))
        row, col = np.arange(ny) // size, np.arange(nx) // size
        rows, cols = np.bincount(row), np.bincount(col)
        water = np.maximum(grid.depth, 0.0)
        starts = (np.arange(0, ny, size), np.arange(0, nx, size))
        summed = np.add.reduceat(np.add.reduceat(water, starts[0], 0), starts[1], 1)
        return cls(
            lon=np.bincount(col, grid.lon) / cols,
            lat=np.bincount(row, grid.lat) / rows,
            depth=summed / np.outer(rows, cols),
            row=row,
            col=col,
        )

    def uplift(self, fault: Subfault) -> Array:
        """Return the fault's unfiltered uplift at the blocks' centres."""
        moved: Array = horizontal_uplift(
            deformation([fault], self.lon, self.lat), self.depth, self.lon, self.lat
        )
        return moved

    def spread(self, field: Array, rows: slice, cols: slice) -> Array:
        """Return a field on the blocks at the grid's rows and cols."""
        spread: Array = field[self.row[rows, None], self.col[None, cols]]
        return spread


def _span(axis: Array, low: float, high: float) -> slice:
    inside = np.flatnonzero((axis >= low) & (axis <= high))
    if not inside.size:
        raise ValueError(
            f"the source's window, {low:.2f} to {high:.2f}, lies outside the "
            f"grid's {axis[0]:.2f} to {axis[-1]:.2f}"
        )
    return slice(int(inside[0]), int(inside[-1]) + 1)
