"""The legacy model: the DHN pipeline ported from its Fortran and MATLAB.

Each stage hands the next its results in memory. Every value is rounded as
the old stage's text file printed it, so the numbers match the old
pipeline's exactly (docs/science.md).
"""

from collections.abc import Callable
from pathlib import Path

import numpy as np

from tsdhn.domain import EarthquakeInput
from tsdhn.forecast import FORECAST_DIR
from tsdhn.legacy.deform import uplift
from tsdhn.legacy.fault_plane import Hypocentre, fault_plane
from tsdhn.legacy.fixed_width import write_gauges, write_max_heights
from tsdhn.legacy.propagation import FRAME_STRIDE, Propagation, propagate
from tsdhn.legacy.render.arrival_map import draw_arrival_map
from tsdhn.legacy.render.mareogram import plot_mareogram
from tsdhn.legacy.render.max_height_map import (
    CELL_DEGREES,
    SOUTH_EDGE,
    WEST_EDGE,
    draw_max_height_map,
)
from tsdhn.legacy.render.meca import meca_spec
from tsdhn_ttt import read_bathymetry, travel_times
from tsunami import gridfile

__all__ = [
    "CHECKPOINT",
    "STAGES",
    "WORLD_BATHYMETRY",
    "run_legacy",
    "write_map_layers",
]

STAGES = (
    "fault_plane",
    "uplift",
    "propagation",
    "max_height_map",
    "mareogram",
    "arrival_times",
    "arrival_map",
)

WORLD_BATHYMETRY = "ttt_mundo/cortado.i2"

# The tsunami solver's saved state, which a restarted job resumes from.
CHECKPOINT = "tsunami.checkpoint.npz"

# The solver's raw results, in the files and layouts DHN researchers read.
SOLVER_DIR = "zfolder"


def run_legacy(
    data: EarthquakeInput,
    model_dir: Path,
    work_dir: Path,
    on_stage: Callable[[str], None],
) -> None:
    """Draw `maxola.pdf`, `mareograma.svg` and `ttt.pdf` under `work_dir`.

    The solver's gauges and maximum heights go to SOLVER_DIR as well.

    `on_stage` hears each name of STAGES as that stage starts.
    """
    on_stage("fault_plane")
    source = Hypocentre.of(data)
    plane = fault_plane(source, model_dir)
    meca = meca_spec(source, plane)

    on_stage("uplift")
    sea_floor = uplift(plane)

    on_stage("propagation")
    waves = propagate(plane.window, sea_floor, model_dir, work_dir / CHECKPOINT)
    (work_dir / SOLVER_DIR).mkdir(exist_ok=True)
    write_gauges(work_dir / SOLVER_DIR / "green.dat", waves.minutes, waves.gauges)
    write_max_heights(work_dir / SOLVER_DIR / "zmax_a.grd", waves.zmax)
    write_map_layers(work_dir / FORECAST_DIR, waves)

    on_stage("max_height_map")
    draw_max_height_map(work_dir, waves.zmax, meca)

    on_stage("mareogram")
    plot_mareogram(work_dir, waves.minutes, waves.gauges)

    on_stage("arrival_times")
    bathymetry = read_bathymetry(model_dir / WORLD_BATHYMETRY)
    arrival = travel_times(bathymetry, meca["longitude"], meca["latitude"])

    on_stage("arrival_map")
    draw_arrival_map(work_dir, bathymetry, arrival.hours, meca)


def write_map_layers(folder: Path, waves: Propagation) -> None:
    """Write the grids the web map draws, as the forecast writes them.

    The maximum height and the arrival time are on the solver's cells, NaN on
    land; the arrival is the solver's first 1 cm of sea, not the TTT hours
    `ttt.pdf` draws. `frames.i8` is the timelapse of the sea surface.
    """
    folder.mkdir(parents=True, exist_ok=True)
    ia, ja = waves.zmax.shape
    lon = (WEST_EDGE + (np.arange(ia) + 0.5) * CELL_DEGREES).astype(np.float64)
    lat = (SOUTH_EDGE + (np.arange(ja) + 0.5) * CELL_DEGREES).astype(np.float64)
    land = ~waves.wet.T
    for name, values, unit in (
        ("zmax", waves.zmax, "m"),
        ("arrival", waves.arrival, "s"),
    ):
        grid = values.T.astype(np.float64)
        grid[land] = np.nan
        gridfile.write(folder / name, lon, lat, grid, unit)
    stride = FRAME_STRIDE
    frames = waves.frames.transpose(0, 2, 1).astype(np.float64)
    frames[:, land[::stride, ::stride]] = np.nan
    gridfile.write_frames(
        folder / "frames",
        lon[::stride],
        lat[::stride],
        waves.frame_seconds.astype(np.float64),
        frames,
        "m",
    )
