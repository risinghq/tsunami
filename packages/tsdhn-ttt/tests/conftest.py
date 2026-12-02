from collections.abc import Callable
from pathlib import Path

import numpy as np
import pytest

from tsdhn_ttt.grid import Bathymetry, write_bathymetry

type WriteI2 = Callable[..., Path]


@pytest.fixture
def write_i2(tmp_path: Path) -> WriteI2:
    """Write a depth array as a GMT native 16-bit grid and return its path."""

    def write(
        depth: np.ndarray,
        *,
        x_min: float = 0.0,
        y_max: float = 1.0,
        step: float = 0.1,
        node_offset: int = 0,
        name: str = "depth.i2",
    ) -> Path:
        ny, nx = depth.shape
        span = 1 - node_offset
        bathymetry = Bathymetry(
            x_min=x_min,
            x_max=x_min + (nx - span) * step,
            y_min=y_max - (ny - span) * step,
            y_max=y_max,
            node_offset=node_offset,
            depth=depth.astype(np.float32),
        )
        path = tmp_path / name
        write_bathymetry(path, bathymetry)
        return path

    return write


@pytest.fixture
def ocean() -> np.ndarray:
    """A 4 km deep ocean, 21 rows by 30 columns."""
    return np.full((21, 30), -4000, dtype=np.int16)
