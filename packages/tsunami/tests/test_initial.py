from dataclasses import replace

import numpy as np
import pytest

from tsunami.domain import Grid
from tsunami.initial import surface, window
from tsunami.source import Subfault, deformation, horizontal_uplift, kajiura_filter

# Ten degrees of sea at 2', deepening eastward, around a thrust at its centre.
STEP = 1 / 30
AXIS = np.arange(-5.0 + STEP / 2, 5.0, STEP)
GRID = Grid(
    lon=AXIS,
    lat=AXIS,
    depth=np.tile(3000.0 + 200.0 * (AXIS + 5.0), (AXIS.size, 1)),
)
FAULT = Subfault(0.0, 0.0, 20e3, 0.0, 15.0, 90.0, 50e3, 40e3, 2.0)


def test_the_uplift_keeps_the_tail_beyond_the_subfaults_window() -> None:
    lifted = surface(GRID, [FAULT])

    # The same steps at the grid's step over the whole grid.
    whole = kajiura_filter(
        horizontal_uplift(
            deformation([FAULT], GRID.lon, GRID.lat), GRID.depth, GRID.lon, GRID.lat
        ),
        GRID.depth,
        GRID.lon,
        GRID.lat,
    )
    rows, cols = window(GRID, [FAULT])
    outside = np.ones(GRID.depth.shape, dtype=bool)
    outside[rows, cols] = False
    # The tail outside the window holds a share of the volume worth keeping.
    assert abs(whole[outside].sum()) > 0.05 * abs(whole.sum())
    np.testing.assert_allclose(lifted.sum(), whole.sum(), rtol=5e-3)
    assert np.abs(lifted - whole).max() < 1e-2 * whole.max()


def test_a_source_a_turn_away_from_the_grid_names_both_bounds() -> None:
    with pytest.raises(ValueError, match=r"lies outside the grid's -4\.98 to 4\.98"):
        window(GRID, [replace(FAULT, lon=360.0)])
