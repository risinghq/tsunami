import csv
import json
from collections.abc import Callable
from dataclasses import dataclass
from importlib.resources import files
from pathlib import Path
from typing import Any, Literal

from tsdhn.calculator import TsunamiCalculator
from tsdhn.domain import (
    CalculationResponse,
    EarthquakeInput,
    Flood,
    Model,
    TsunamiTravelResponse,
)
from tsdhn.forecast import STAGES as FORECAST_STAGES
from tsdhn.forecast import run_forecast, scenario_of
from tsdhn.inundation import STAGE as INUNDATION_STAGE
from tsdhn.inundation import require_flood, run_inundation
from tsdhn.legacy import STAGES as LEGACY_STAGES
from tsdhn.legacy import run_legacy
from tsdhn.runtime import RuntimeContext
from tsdhn.utils.file_utils import prepare_work_dir

__all__ = [
    "OUTPUT_SPECS",
    "SPECS_BY_NAME",
    "JobKind",
    "OutputFile",
    "OutputSpec",
    "ProgressCallback",
    "SimulationEngine",
    "SimulationOutputs",
    "SimulationRequest",
    "SimulationResult",
    "Storage",
    "jobs_of",
    "run_simulation",
    "write_simulation_outputs",
]


ProgressCallback = Callable[[str, dict[str, Any]], None]

JobKind = Literal["wave", "flood"]
"""A part of a run that a worker claims on its own.

A `wave` job computes the source, the arrival times and the wave. A `flood` job
floods the coast the input names. Neither reads the other's files.
"""


def _noop(_message: str, _details: dict[str, Any]) -> None:
    return None


def jobs_of(data: EarthquakeInput) -> tuple[JobKind, ...]:
    """The jobs a run of this input splits into."""
    return ("wave", "flood") if data.flood is not None else ("wave",)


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
        return jobs_of(self.input) if self.job is None else (self.job,)


@dataclass(frozen=True)
class OutputFile:
    name: str
    path: Path
    content_type: str


Storage = Literal["object", "document", "result"]


@dataclass(frozen=True)
class OutputSpec:
    """One file a run can publish. `required` files exist after every run.

    `storage` says where the compute service keeps it. An `object` goes to
    object storage. A `document` is a small JSON file kept with the job row,
    so a page reads it in the query that loads the job. A `result` is the
    calculation or travel times the run already reports as a field. `job` names
    the job that writes it.
    """

    name: str
    relative_path: str
    content_type: str
    required: bool
    storage: Storage = "object"
    job: JobKind = "wave"

    @property
    def filename(self) -> str:
        return Path(self.relative_path).name


def parse_output_specs(entries: list[dict[str, Any]]) -> tuple[OutputSpec, ...]:
    """Specs from catalogue entries.

    Each stored file name is unique, because outputs are stored flat by file name.
    """
    specs = tuple(
        OutputSpec(
            name=entry["name"],
            relative_path=entry["path"],
            content_type=entry["content_type"],
            required=entry["required"],
            storage=entry["storage"],
            job=entry["job"],
        )
        for entry in entries
    )
    filenames = [spec.filename for spec in specs]
    if len(set(filenames)) != len(filenames):
        raise ValueError("outputs.json repeats a file name")
    return specs


def _load_output_specs() -> tuple[OutputSpec, ...]:
    """The specs in `tsdhn/data/outputs.json`, which the web reads too."""
    text = files("tsdhn.data").joinpath("outputs.json").read_text(encoding="utf-8")
    return parse_output_specs(json.loads(text))


OUTPUT_SPECS = _load_output_specs()

SPECS_BY_NAME: dict[str, OutputSpec] = {spec.name: spec for spec in OUTPUT_SPECS}


@dataclass(frozen=True)
class SimulationOutputs:
    root: Path
    files: tuple[OutputFile, ...]

    def by_name(self) -> dict[str, OutputFile]:
        return {output.name: output for output in self.files}

    def objects(self) -> tuple[OutputFile, ...]:
        """The files that go to object storage."""
        return tuple(f for f in self.files if SPECS_BY_NAME[f.name].storage == "object")

    def documents(self) -> dict[str, Any]:
        """The parsed `document` outputs, by name."""
        return {
            f.name: json.loads(f.path.read_text(encoding="utf-8"))
            for f in self.files
            if SPECS_BY_NAME[f.name].storage == "document"
        }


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
        if request.job == "flood":
            raise ValueError("a flood job needs an input that floods a coast")
        return None
    if request.model != "forecast":
        raise ValueError("only a forecast floods a coast")
    require_flood(request.input, flood, model_dir)
    return flood


def _stages(model: Model, *, wave: bool, flood: bool) -> tuple[str, ...]:
    stages: tuple[str, ...] = ()
    if wave:
        stages = LEGACY_STAGES if model == "legacy" else FORECAST_STAGES
    if flood:
        stages = (*stages, INUNDATION_STAGE)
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
            on_stage(INUNDATION_STAGE)
            run_inundation(
                scenario_of(request.input, calculation),
                flood,
                runtime.model_dir,
                request.work_dir,
                lambda fraction: on_stage(INUNDATION_STAGE, fraction),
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


def write_simulation_outputs(
    *,
    request: SimulationRequest,
    calculation: CalculationResponse,
    travel_times: TsunamiTravelResponse | None,
    runtime: RuntimeContext,
) -> SimulationOutputs:
    """Write the wave job's record files, then list the outputs of the run's jobs."""
    root = request.work_dir
    if travel_times is not None:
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

    jobs = request.jobs
    outputs = [
        OutputFile(spec.name, root / spec.relative_path, spec.content_type)
        for spec in OUTPUT_SPECS
        if spec.job in jobs and (spec.required or (root / spec.relative_path).is_file())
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
