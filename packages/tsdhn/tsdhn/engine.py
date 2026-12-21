"""A run: the calculator, then the stages of its model, then its files."""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from tsdhn.calculator import TsunamiCalculator
from tsdhn.coasts import load_coasts
from tsdhn.domain import (
    CalculationResponse,
    EarthquakeInput,
    Flood,
    JobKind,
    Model,
    TsunamiTravelResponse,
)
from tsdhn.flood import STAGE as FLOOD_STAGE
from tsdhn.flood import require_flood, run_flood
from tsdhn.forecast import BATHYMETRY, run_forecast, scenario_of
from tsdhn.forecast import STAGES as FORECAST_STAGES
from tsdhn.legacy.model import STAGES as LEGACY_STAGES
from tsdhn.legacy.model import run_legacy
from tsdhn.outputs import (
    SimulationOutputs,
    collect_outputs,
    write_provenance,
    write_records,
)
from tsdhn.runtime import REQUIRED_MODEL_FILES, RuntimeContext
from tsdhn.utils.file_utils import prepare_work_dir

__all__ = [
    "ProgressCallback",
    "SimulationEngine",
    "SimulationRequest",
    "SimulationResult",
    "run_simulation",
]


ProgressCallback = Callable[[str, dict[str, Any]], None]


def _noop(_message: str, _details: dict[str, Any]) -> None:
    return None


@dataclass(frozen=True)
class SimulationRequest:
    """One run on this machine. `job` runs one part; None runs every part."""

    input: EarthquakeInput
    work_dir: Path
    model: Model
    model_dir: Path | None = None
    model_version: str | None = None
    resume: bool = False
    job: JobKind | None = None

    @property
    def jobs(self) -> tuple[JobKind, ...]:
        if self.job is not None:
            return (self.job,)
        return ("wave",) if self.input.flood is None else ("wave", "flood")


@dataclass(frozen=True)
class SimulationResult:
    """What a run computed. `travel_times` is None when the run had no wave job."""

    calculation: CalculationResponse
    travel_times: TsunamiTravelResponse | None
    runtime: RuntimeContext
    outputs: SimulationOutputs


def _flood_to_run(request: SimulationRequest, model_dir: Path) -> Flood | None:
    """The coast this request floods, once its model and assets allow it."""
    if "flood" not in request.jobs:
        return None
    flood = request.input.flood
    if flood is None:
        raise ValueError("a flood job needs an input that floods a coast")
    if request.model != "forecast":
        raise ValueError("only a forecast floods a coast")
    require_flood(request.input, flood, model_dir)
    return flood


def _stages(model: Model, *, wave: bool, flood: bool) -> tuple[str, ...]:
    stages: tuple[str, ...] = ()
    if wave:
        stages = LEGACY_STAGES if model == "legacy" else FORECAST_STAGES
    if flood:
        stages = (*stages, FLOOD_STAGE)
    return stages


class SimulationEngine:
    def run(
        self,
        request: SimulationRequest,
        *,
        on_progress: ProgressCallback = _noop,
    ) -> SimulationResult:
        runtime = RuntimeContext.resolve(
            model_dir=request.model_dir,
            model_version=request.model_version,
        )
        wave = "wave" in request.jobs
        flood = _flood_to_run(request, runtime.model_dir)
        calculator = TsunamiCalculator(runtime.model_dir)
        prepare_work_dir(request.work_dir, resume=request.resume)

        # A flood job needs the source too: the scenario it floods comes from it.
        on_progress("Running earthquake calculations", {})
        calculation = calculator.calculate_earthquake_parameters(request.input)
        on_progress(
            "Earthquake calculations complete",
            {"calculation": calculation.model_dump(mode="json")},
        )

        travel_times = None
        if wave:
            on_progress("Calculating tsunami travel times", {})
            travel_times = calculator.calculate_tsunami_travel_times(request.input)
            on_progress(
                "Tsunami calculations complete",
                {"travel_times": travel_times.model_dump(mode="json")},
            )

        stages = _stages(request.model, wave=wave, flood=flood is not None)

        def on_stage(name: str, fraction: float = 0.0) -> None:
            details: dict[str, Any] = {
                "step": name,
                "step_index": stages.index(name) + 1,
                "total_steps": len(stages),
            }
            if fraction:
                details["fraction"] = fraction
            on_progress(f"Processing {name}", details)

        if wave and request.model == "legacy":
            run_legacy(request.input, runtime.model_dir, request.work_dir, on_stage)
        elif wave:
            run_forecast(
                request.input,
                scenario_of(request.input, calculation),
                runtime.model_dir,
                request.work_dir,
                on_stage,
            )
        if flood is not None:
            on_stage(FLOOD_STAGE)
            run_flood(
                scenario_of(request.input, calculation),
                flood,
                runtime.model_dir,
                request.work_dir,
                lambda fraction: on_stage(FLOOD_STAGE, fraction),
            )

        if travel_times is not None:
            write_records(
                request.work_dir,
                data=request.input,
                calculation=calculation,
                travel_times=travel_times,
            )
            wave_files = (BATHYMETRY,) if request.model == "forecast" else ()
            write_provenance(
                request.work_dir,
                "wave",
                runtime.provenance((*REQUIRED_MODEL_FILES, *wave_files)),
            )
        if flood is not None:
            coast_file = load_coasts()[flood.coast].file
            write_provenance(
                request.work_dir,
                "flood",
                runtime.provenance((*REQUIRED_MODEL_FILES, BATHYMETRY, coast_file)),
            )
        outputs = collect_outputs(request.work_dir, request.jobs)
        on_progress(
            "Simulation completed successfully",
            {"outputs": [output.name for output in outputs.files]},
        )
        return SimulationResult(
            calculation=calculation,
            travel_times=travel_times,
            runtime=runtime,
            outputs=outputs,
        )


def run_simulation(
    data: EarthquakeInput,
    work_dir: Path,
    *,
    model: Model,
    model_dir: Path | None = None,
    model_version: str | None = None,
    resume: bool = False,
    job: JobKind | None = None,
    on_progress: ProgressCallback = _noop,
) -> SimulationResult:
    request = SimulationRequest(
        input=data,
        work_dir=work_dir,
        model_dir=model_dir,
        model_version=model_version,
        resume=resume,
        model=model,
        job=job,
    )
    return SimulationEngine().run(request, on_progress=on_progress)
