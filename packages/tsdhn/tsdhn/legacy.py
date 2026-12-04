"""The legacy model: the DHN pipeline ported from its Fortran and MATLAB.

Each stage hands the next its results in memory. Every value is rounded as
the old stage's text file printed it, so the numbers match the old
pipeline's exactly (docs/science.md).
"""

from collections.abc import Callable
from pathlib import Path

from tsdhn.deform import uplift
from tsdhn.domain import EarthquakeInput
from tsdhn.fault_plane import Hypocentre, fault_plane
from tsdhn.fixed_width import write_gauges, write_max_heights
from tsdhn.render.maxola import generate_maxola_plot
from tsdhn.render.meca import meca_spec
from tsdhn.render.point_ttt import generate_ttt_map
from tsdhn.render.ttt_max import plot_mareogram
from tsdhn.tsunami import propagate
from tsdhn_ttt import read_bathymetry, travel_times

__all__ = ["CHECKPOINT", "STAGES", "WORLD_BATHYMETRY", "run_legacy"]

STAGES = (
    "fault_plane",
    "deform",
    "tsunami",
    "maxola",
    "ttt_max",
    "ttt_inverso",
    "point_ttt",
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

    on_stage("deform")
    sea_floor = uplift(plane)

    on_stage("tsunami")
    waves = propagate(plane.window, sea_floor, model_dir, work_dir / CHECKPOINT)
    (work_dir / SOLVER_DIR).mkdir(exist_ok=True)
    write_gauges(work_dir / SOLVER_DIR / "green.dat", waves.minutes, waves.gauges)
    write_max_heights(work_dir / SOLVER_DIR / "zmax_a.grd", waves.zmax)

    on_stage("maxola")
    generate_maxola_plot(work_dir, waves.zmax, meca)

    on_stage("ttt_max")
    plot_mareogram(work_dir, waves.minutes, waves.gauges)

    on_stage("ttt_inverso")
    bathymetry = read_bathymetry(model_dir / WORLD_BATHYMETRY)
    arrival = travel_times(bathymetry, meca["longitude"], meca["latitude"])

    on_stage("point_ttt")
    generate_ttt_map(work_dir, bathymetry, arrival.hours, meca)
