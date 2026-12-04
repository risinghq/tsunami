import csv
import json
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from tsdhn.calculator import TsunamiCalculator
from tsdhn.domain import (
    CalculationResponse,
    EarthquakeInput,
    Model,
    TsunamiTravelResponse,
)
from tsdhn.external import ensure_executables
from tsdhn.forecast import forecast_step
from tsdhn.pipeline.types import ProcessingStep
from tsdhn.runtime import RuntimeContext
from tsdhn.utils.file_utils import prepare_simulation_workspace
from tsdhn.utils.processing import is_step_complete, process_step

__all__ = [
    "OutputFile",
    "ProgressCallback",
    "SimulationEngine",
    "SimulationOutputs",
    "SimulationRequest",
    "SimulationResult",
    "run_simulation",
    "step_directory",
    "write_simulation_outputs",
]


def step_directory(work_dir: Path, step: ProcessingStep) -> Path:
    """Where `step` runs: the job work_dir, or a subdirectory of it."""
    return work_dir / step.working_dir if step.working_dir else work_dir


ProgressCallback = Callable[[str, dict[str, Any]], None]


def _noop(_message: str, _details: dict[str, Any]) -> None:
    return None


@dataclass(frozen=True)
class SimulationRequest:
    input: EarthquakeInput
    work_dir: Path
    model_dir: Path | None = None
    model_version: str | None = None
    resume: bool = False
    model: Model = "legacy"


@dataclass(frozen=True)
class OutputFile:
    name: str
    path: Path
    content_type: str


@dataclass(frozen=True)
class SimulationOutputs:
    root: Path
    files: tuple[OutputFile, ...]

    def by_name(self) -> dict[str, OutputFile]:
        return {output.name: output for output in self.files}


@dataclass(frozen=True)
class SimulationResult:
    calculation: CalculationResponse
    travel_times: TsunamiTravelResponse
    runtime: RuntimeContext
    outputs: SimulationOutputs


class SimulationEngine:
    def __init__(self, steps: tuple[ProcessingStep, ...] | None = None) -> None:
        """`steps` replaces the legacy pipeline; a forecast job ignores it."""
        self.steps = steps

    def _steps(
        self,
        request: SimulationRequest,
        calculation: CalculationResponse,
        model_dir: Path,
    ) -> tuple[ProcessingStep, ...]:
        if request.model == "forecast":
            return (forecast_step(request.input, calculation, model_dir),)
        if self.steps is not None:
            return self.steps
        # Imported here because the legacy registry loads pygmt, which needs
        # libgmt; a forecast job runs on a host without GMT.
        from tsdhn.pipeline.registry import DEFAULT_PIPELINE

        return DEFAULT_PIPELINE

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
        calculator = TsunamiCalculator(runtime.model_dir)
        prepare_simulation_workspace(
            runtime.model_dir, request.work_dir, resume=request.resume
        )

        on_progress("Running earthquake calculations", {})
        calculation = calculator.calculate_earthquake_parameters(
            request.input,
            request.work_dir,
        )
        on_progress(
            "Earthquake calculations complete",
            {"calculation": calculation.model_dump(mode="json")},
        )

        on_progress("Calculating tsunami travel times", {})
        travel_times = calculator.calculate_tsunami_travel_times(request.input)
        on_progress(
            "Tsunami calculations complete",
            {"travel_times": travel_times.model_dump(mode="json")},
        )

        steps = self._steps(request, calculation, runtime.model_dir)
        system_executables = tuple(
            executable
            for step in steps
            for executable in step.required_system_executables
        )
        ensure_executables(system_executables)
        total_steps = len(steps)
        for index, step in enumerate(steps, start=1):
            step_dir = step_directory(request.work_dir, step)
            step_dir.mkdir(parents=True, exist_ok=True)

            if request.resume and is_step_complete(step, step_dir):
                on_progress(
                    f"Skipping completed step {step.name}",
                    {
                        "step": step.name,
                        "step_index": index,
                        "total_steps": total_steps,
                    },
                )
                continue

            on_progress(
                f"Processing {step.name}",
                {"step": step.name, "step_index": index, "total_steps": total_steps},
            )
            process_step(step, step_dir)

        outputs = write_simulation_outputs(
            request=request,
            calculation=calculation,
            travel_times=travel_times,
            runtime=runtime,
        )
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
    model_dir: Path | None = None,
    model_version: str | None = None,
    resume: bool = False,
    model: Model = "legacy",
    on_progress: ProgressCallback = _noop,
) -> SimulationResult:
    request = SimulationRequest(
        input=data,
        work_dir=work_dir,
        model_dir=model_dir,
        model_version=model_version,
        resume=resume,
        model=model,
    )
    return SimulationEngine().run(request, on_progress=on_progress)


def write_simulation_outputs(
    *,
    request: SimulationRequest,
    calculation: CalculationResponse,
    travel_times: TsunamiTravelResponse,
    runtime: RuntimeContext,
) -> SimulationOutputs:
    root = request.work_dir
    _write_json(root / "input.json", request.input.model_dump(mode="json"))
    _write_json(root / "calculation.json", calculation.model_dump(mode="json"))
    _write_json(root / "travel_times.json", travel_times.model_dump(mode="json"))
    _write_travel_times_csv(root / "travel_times.csv", travel_times)
    _write_json(
        root / "runtime.json",
        {
            "model_dir": str(runtime.model_dir),
            "model_version": runtime.model_version,
            "capabilities": {
                name: {
                    "available": status.available,
                    "version": status.version,
                    "path": status.path,
                    "detail": status.detail,
                }
                for name, status in runtime.capabilities.items()
            },
        },
    )

    outputs = [
        OutputFile("input", root / "input.json", "application/json"),
        OutputFile("runtime", root / "runtime.json", "application/json"),
        OutputFile("calculation", root / "calculation.json", "application/json"),
        OutputFile("travel_times_json", root / "travel_times.json", "application/json"),
        OutputFile("travel_times_csv", root / "travel_times.csv", "text/csv"),
    ]
    for name, relative_path, content_type in (
        ("max_height_map", "maxola.pdf", "application/pdf"),
        ("arrival_time_map", "ttt.pdf", "application/pdf"),
        ("mareogram", "mareograma.svg", "image/svg+xml"),
        ("max_height_grid", "forecast/zmax.u16", "application/octet-stream"),
        ("max_height_grid_header", "forecast/zmax.json", "application/json"),
        ("arrival_time_grid", "forecast/arrival.u16", "application/octet-stream"),
        ("arrival_time_grid_header", "forecast/arrival.json", "application/json"),
        ("station_records", "forecast/stations.json", "application/json"),
    ):
        path = root / relative_path
        if path.is_file():
            outputs.append(OutputFile(name, path, content_type))

    return SimulationOutputs(root=root, files=tuple(outputs))


def _write_json(path: Path, data: object) -> None:
    path.write_text(
        json.dumps(data, ensure_ascii=True, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def _write_travel_times_csv(path: Path, travel_times: TsunamiTravelResponse) -> None:
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["port", "arrival_time", "distance_km"])
        for port, arrival_time in travel_times.arrival_times.items():
            writer.writerow([port, arrival_time, travel_times.distances.get(port, "")])
