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
from tsdhn.forecast import STAGES as FORECAST_STAGES
from tsdhn.forecast import run_forecast
from tsdhn.legacy import STAGES as LEGACY_STAGES
from tsdhn.legacy import run_legacy
from tsdhn.runtime import RuntimeContext
from tsdhn.utils.file_utils import prepare_work_dir

__all__ = [
    "OUTPUT_SPECS",
    "OutputFile",
    "OutputSpec",
    "ProgressCallback",
    "SimulationEngine",
    "SimulationOutputs",
    "SimulationRequest",
    "SimulationResult",
    "run_simulation",
    "write_simulation_outputs",
]


ProgressCallback = Callable[[str, dict[str, Any]], None]


def _noop(_message: str, _details: dict[str, Any]) -> None:
    return None


@dataclass(frozen=True)
class SimulationRequest:
    input: EarthquakeInput
    work_dir: Path
    model: Model
    model_dir: Path | None = None
    model_version: str | None = None
    resume: bool = False


@dataclass(frozen=True)
class OutputFile:
    name: str
    path: Path
    content_type: str


@dataclass(frozen=True)
class OutputSpec:
    """One file a run can publish. `required` files exist after every run."""

    name: str
    relative_path: str
    content_type: str
    required: bool

    @property
    def filename(self) -> str:
        return Path(self.relative_path).name


# Each stored file name is unique, because outputs are stored flat by file name.
OUTPUT_SPECS: tuple[OutputSpec, ...] = (
    OutputSpec("input", "input.json", "application/json", required=True),
    OutputSpec("runtime", "runtime.json", "application/json", required=True),
    OutputSpec("calculation", "calculation.json", "application/json", required=True),
    OutputSpec(
        "travel_times_json", "travel_times.json", "application/json", required=True
    ),
    OutputSpec("travel_times_csv", "travel_times.csv", "text/csv", required=True),
    OutputSpec("max_height_map", "maxola.pdf", "application/pdf", required=False),
    OutputSpec("arrival_time_map", "ttt.pdf", "application/pdf", required=False),
    OutputSpec("mareogram", "mareograma.svg", "image/svg+xml", required=False),
    OutputSpec(
        "max_height_grid",
        "forecast/zmax.u16",
        "application/octet-stream",
        required=False,
    ),
    OutputSpec(
        "max_height_grid_header",
        "forecast/zmax.json",
        "application/json",
        required=False,
    ),
    OutputSpec(
        "arrival_time_grid",
        "forecast/arrival.u16",
        "application/octet-stream",
        required=False,
    ),
    OutputSpec(
        "arrival_time_grid_header",
        "forecast/arrival.json",
        "application/json",
        required=False,
    ),
    OutputSpec(
        "station_records", "forecast/stations.json", "application/json", required=False
    ),
    OutputSpec("tides", "forecast/tides.json", "application/json", required=False),
)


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
        prepare_work_dir(request.work_dir, resume=request.resume)

        on_progress("Running earthquake calculations", {})
        calculation = calculator.calculate_earthquake_parameters(request.input)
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

        stages = LEGACY_STAGES if request.model == "legacy" else FORECAST_STAGES

        def on_stage(name: str) -> None:
            details = {
                "step": name,
                "step_index": stages.index(name) + 1,
                "total_steps": len(stages),
            }
            on_progress(f"Processing {name}", details)

        if request.model == "legacy":
            run_legacy(request.input, runtime.model_dir, request.work_dir, on_stage)
        else:
            run_forecast(
                request.input,
                calculation,
                runtime.model_dir,
                request.work_dir,
                on_stage,
            )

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
    model: Model,
    model_dir: Path | None = None,
    model_version: str | None = None,
    resume: bool = False,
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
        },
    )

    outputs = [
        OutputFile(spec.name, root / spec.relative_path, spec.content_type)
        for spec in OUTPUT_SPECS
        if spec.required or (root / spec.relative_path).is_file()
    ]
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
            writer.writerow(
                [
                    port,
                    f"{arrival_time:%Y-%m-%dT%H:%M:%SZ}",
                    travel_times.distances.get(port, ""),
                ]
            )
