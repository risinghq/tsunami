"""A GeoClaw run directory: topography, seafloor uplift and nested levels.

`write_run` writes the files and `run.json`, then copies `setrun.py`, which
reads that JSON with clawpack's own Python. Running it writes GeoClaw's
`.data` files. `xgeoclaw` started in the directory then writes its output,
`fgmax0001.txt` among it, beside them.
"""

import json
import shutil
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np

from tsunami.domain import Grid
from tsunami.inundation.topography import write_topo
from tsunami.source import write_dtopo
from tsunami.source.geo import Array

SETRUN = Path(__file__).with_name("setrun.py")


@dataclass(frozen=True)
class Box:
    west: float
    east: float
    south: float
    north: float


@dataclass(frozen=True)
class Region:
    """Where and from when GeoClaw may refine to levels min_level..max_level.

    Levels count from 1, the coarsest. A region with min_level equal to
    max_level forces that level inside it.
    """

    box: Box
    min_level: int
    max_level: int
    start: float = 0.0


@dataclass(frozen=True)
class Layout:
    """The nested levels of a run, its regions and where maxima are kept.

    The domain holds whole cells of `step` degrees at level 1. Each level
    divides its parent's cells by its ratio. fgmax keeps the maxima on the
    finest level's cell centres inside its box from fgmax_start seconds.
    """

    domain: Box
    step: float
    ratios: tuple[int, ...]
    regions: tuple[Region, ...]
    fgmax: Box
    fgmax_start: float
    duration: float
    manning: float = 0.025
    outputs: int = 6

    @property
    def finest(self) -> float:
        return self.step / float(np.prod(self.ratios))


def write_run(
    directory: Path,
    layout: Layout,
    topography: Sequence[Grid],
    uplift: tuple[Array, Array, Array],
) -> Path:
    """Write a run directory and return the path of its run.json.

    `topography` lists grids from coarsest to finest. GeoClaw uses the
    finest that covers a point. `uplift` holds the seafloor uplift's
    longitudes, latitudes and metres up, which the report needs again.
    """
    directory.mkdir(parents=True, exist_ok=True)
    topo = []
    for index, grid in enumerate(topography):
        name = f"topo{index}.tt3"
        write_topo(directory / name, grid)
        topo.append(name)
    lon, lat, up = uplift
    write_dtopo(directory / "uplift.tt3", lon, lat, up)
    np.savez(directory / "uplift.npz", lon=lon, lat=lat, up=up)
    settings = {
        **asdict(layout),
        "finest": layout.finest,
        "topo": topo,
        "dtopo": "uplift.tt3",
    }
    path = directory / "run.json"
    path.write_text(json.dumps(settings, indent=2) + "\n")
    shutil.copy(SETRUN, directory / "setrun.py")
    return path
