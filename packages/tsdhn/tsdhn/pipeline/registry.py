from collections.abc import Callable
from pathlib import Path

from tsdhn.deform import run_deform
from tsdhn.fault_plane import run_fault_plane
from tsdhn.pipeline.types import ProcessingStep, StepFunction
from tsdhn.render.maxola import generate_maxola_plot
from tsdhn.render.point_ttt import generate_ttt_map
from tsdhn.render.ttt_inverso import ttt_inverso_python
from tsdhn.render.ttt_max import process_tsunami_data
from tsdhn.tsunami import run_tsunami

__all__ = ["DEFAULT_PIPELINE"]


def _work_only(runner: Callable[[Path], None]) -> StepFunction:
    """Adapt a step that reads nothing from the model directory."""

    def run(work_dir: Path, _model_dir: Path) -> None:
        runner(work_dir)

    return run


DEFAULT_PIPELINE: tuple[ProcessingStep, ...] = (
    ProcessingStep(
        name="fault_plane",
        outputs=("pfalla.inp", "xyo.dat", "meca.dat"),
        runner=run_fault_plane,
    ),
    ProcessingStep(
        name="deform",
        outputs=("deform_a.grd",),
        runner=_work_only(run_deform),
    ),
    ProcessingStep(
        name="tsunami",
        outputs=("zfolder/green.dat", "zfolder/zmax_a.grd"),
        runner=run_tsunami,
    ),
    ProcessingStep(
        name="maxola",
        outputs=("maxola.pdf",),
        runner=_work_only(generate_maxola_plot),
    ),
    ProcessingStep(
        name="ttt_max",
        outputs=("zfolder/green_rev.dat", "ttt_max.dat", "mareograma.svg"),
        runner=_work_only(process_tsunami_data),
    ),
    ProcessingStep(
        name="ttt_inverso",
        outputs=("ttt.b",),
        runner=ttt_inverso_python,
    ),
    ProcessingStep(
        name="point_ttt",
        outputs=("ttt.pdf",),
        runner=generate_ttt_map,
    ),
)
