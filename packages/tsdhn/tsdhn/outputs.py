"""The files a run leaves behind, and the catalogue that names them."""

import csv
import json
from collections.abc import Collection
from dataclasses import dataclass
from importlib.resources import files
from pathlib import Path
from typing import Any, Literal

from tsdhn.domain import (
    CalculationResponse,
    EarthquakeInput,
    JobKind,
    TsunamiTravelResponse,
)

__all__ = [
    "OutputFile",
    "SimulationOutputs",
    "collect_outputs",
    "parse_output_specs",
    "write_provenance",
    "write_records",
]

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
    storage: Storage
    job: JobKind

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


_SPECS = {spec.name: spec for spec in _load_output_specs()}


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

    def objects(self) -> tuple[OutputFile, ...]:
        """The files that go to object storage."""
        return tuple(f for f in self.files if _SPECS[f.name].storage == "object")

    def documents(self) -> dict[str, Any]:
        """The parsed `document` outputs, by name."""
        return {
            f.name: json.loads(f.path.read_text(encoding="utf-8"))
            for f in self.files
            if _SPECS[f.name].storage == "document"
        }


def write_records(
    root: Path,
    *,
    data: EarthquakeInput,
    calculation: CalculationResponse,
    travel_times: TsunamiTravelResponse,
) -> None:
    """Write what a wave job was asked and what it calculated."""
    _write_json(root / "input.json", data.model_dump(mode="json"))
    _write_json(root / "calculation.json", calculation.model_dump(mode="json"))
    _write_json(root / "travel_times.json", travel_times.model_dump(mode="json"))
    _write_travel_times_csv(root / "travel_times.csv", travel_times)


_PROVENANCE: dict[JobKind, str] = {"wave": "runtime", "flood": "flood_runtime"}


def write_provenance(root: Path, job: JobKind, provenance: dict[str, Any]) -> None:
    """Write the model data `job` ran on, as `RuntimeContext.provenance` gives it."""
    _write_json(root / _SPECS[_PROVENANCE[job]].relative_path, provenance)


def collect_outputs(root: Path, jobs: Collection[JobKind]) -> SimulationOutputs:
    """List the files these jobs left under `root`."""
    return SimulationOutputs(
        root=root,
        files=tuple(
            OutputFile(spec.name, root / spec.relative_path, spec.content_type)
            for spec in _SPECS.values()
            if spec.job in jobs
            and (spec.required or (root / spec.relative_path).is_file())
        ),
    )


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
