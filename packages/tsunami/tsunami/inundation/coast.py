"""A coast prepared for flooding: its box, its sea floor and its ground.

One file holds what a run needs near the shore, so the machine that floods the
coast never reads a global grid or a DEM tile.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Self

import h5py
import numpy as np

from tsunami.domain import Grid
from tsunami.inundation.box import Box
from tsunami.inundation.nested import Ground

# The ground that is the DEM itself, with its roofs and trees.
SURFACE = "glo30"

# Decimals kept of a depth in metres. The elevation models err by a metre.
_DECIMALS = 2


@dataclass(frozen=True)
class Coast:
    """The box a run floods, with the ground of each elevation model over it.

    approach is the 15 arc-second grid around the box. Every grid in ground is
    on the same 1 arc-second cells.
    """

    box: Box
    approach: Grid
    ground: Mapping[str, Grid]

    def on(self, coarse: Grid, model: str) -> Ground:
        """The run's elevation with the named model's ground, inside coarse."""
        if model not in self.ground:
            raise ValueError(
                f"no ground {model}; the coast has {', '.join(self.ground)}"
            )
        return Ground(coarse, self.approach, self.ground[model])

    def write(self, path: Path) -> None:
        with h5py.File(path, "w") as file:
            file.attrs["box"] = self.box.bounds
            _put(file.create_group("approach"), self.approach)
            ground = file.create_group("ground", track_order=True)
            for model, grid in self.ground.items():
                _put(ground.create_group(model), grid)

    @classmethod
    def read(cls, path: Path) -> Self:
        with h5py.File(path, "r") as file:
            return cls(
                box=Box(*(float(edge) for edge in file.attrs["box"])),
                approach=_get(file["approach"]),
                ground={model: _get(grid) for model, grid in file["ground"].items()},
            )


def _put(group: h5py.Group, grid: Grid) -> None:
    group["lon"], group["lat"] = grid.lon, grid.lat
    depth = np.round(grid.depth, _DECIMALS).astype(np.float32)
    group.create_dataset("depth", data=depth, compression="gzip", shuffle=True)


def _get(group: h5py.Group) -> Grid:
    depth = group["depth"][:].astype(float)
    return Grid(lon=group["lon"][:], lat=group["lat"][:], depth=depth)
