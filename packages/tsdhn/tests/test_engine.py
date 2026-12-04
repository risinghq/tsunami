"""Pipeline sequencing and output collection behavior."""

import json
from pathlib import Path
from typing import Any

import h5py
import numpy as np
import pytest

from tsdhn.domain import CalculationResponse, EarthquakeInput, TsunamiTravelResponse
from tsdhn.engine import (
    SimulationEngine,
    SimulationRequest,
    write_simulation_outputs,
)
from tsdhn.forecast import BATHYMETRY
from tsdhn.pipeline.types import ProcessingStep
from tsdhn.runtime import RuntimeContext
from tsunami.scenario import NODATA

INPUT = EarthquakeInput(Mw=8.0, h=10.0, lat0=-10.0, lon0=280.0, hhmm="0000", dia="00")

CALCULATION = CalculationResponse(
    length=1.0,
    width=1.0,
    dislocation=1.0,
    seismic_moment=1.0,
    tsunami_warning="none",
    distance_to_coast=1.0,
    azimuth=1.0,
    dip=1.0,
    epicenter_location="0.00/0.00",
    rectangle_parameters={},
    rectangle_corners=[],
)

TRAVEL_TIMES = TsunamiTravelResponse(
    arrival_times={"PORT": "01:00"},
    distances={"PORT": 100.0},
    epicenter_info={"lat": "0.0"},
)


class _FakeCalculator:
    def __init__(self, model_dir: Path) -> None:
        self.model_dir = model_dir

    def calculate_earthquake_parameters(
        self, data: EarthquakeInput, work_dir: Path
    ) -> CalculationResponse:
        return CALCULATION

    def calculate_tsunami_travel_times(
        self, data: EarthquakeInput
    ) -> TsunamiTravelResponse:
        return TRAVEL_TIMES


def _write_marker(name: str) -> ProcessingStep:
    def runner(work_dir: Path, _model_dir: Path) -> None:
        (work_dir / name).write_text("ok\n")

    return ProcessingStep(name=name, outputs=(name,), runner=runner)


@pytest.fixture
def fake_engine(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> tuple[SimulationEngine, Path]:
    model_dir = tmp_path / "model"
    model_dir.mkdir()

    def fake_resolve(
        cls: type[RuntimeContext],
        model_dir: Path | None = None,
        *,
        model_version: str | None = None,
    ) -> RuntimeContext:
        return RuntimeContext(
            model_dir=model_dir or (tmp_path / "model"),
            model_version="test",
        )

    monkeypatch.setattr(RuntimeContext, "resolve", classmethod(fake_resolve))
    monkeypatch.setattr("tsdhn.engine.TsunamiCalculator", _FakeCalculator)

    steps = (_write_marker("a.txt"), _write_marker("b.txt"))
    return SimulationEngine(steps=steps), tmp_path


def test_run_executes_steps_in_order_and_reports_progress(
    fake_engine: tuple[SimulationEngine, Path],
) -> None:
    engine, tmp_path = fake_engine
    work_dir = tmp_path / "work"
    work_dir.mkdir()
    events: list[str] = []

    def on_progress(message: str, details: dict[str, Any]) -> None:
        events.append(message)

    request = SimulationRequest(input=INPUT, work_dir=work_dir)
    result = engine.run(request, on_progress=on_progress)

    assert (work_dir / "a.txt").is_file()
    assert (work_dir / "b.txt").is_file()
    assert result.calculation == CALCULATION
    assert result.travel_times == TRAVEL_TIMES
    assert events == [
        "Running earthquake calculations",
        "Earthquake calculations complete",
        "Calculating tsunami travel times",
        "Tsunami calculations complete",
        "Processing a.txt",
        "Processing b.txt",
        "Simulation completed successfully",
    ]


def test_run_skips_completed_steps_on_resume(
    fake_engine: tuple[SimulationEngine, Path],
) -> None:
    engine, tmp_path = fake_engine
    work_dir = tmp_path / "work"
    work_dir.mkdir()

    engine.run(SimulationRequest(input=INPUT, work_dir=work_dir))

    events: list[str] = []
    request = SimulationRequest(input=INPUT, work_dir=work_dir, resume=True)
    engine.run(request, on_progress=lambda message, details: events.append(message))

    assert events == [
        "Running earthquake calculations",
        "Earthquake calculations complete",
        "Calculating tsunami travel times",
        "Tsunami calculations complete",
        "Skipping completed step a.txt",
        "Skipping completed step b.txt",
        "Simulation completed successfully",
    ]


def test_each_step_runs_in_the_job_directory_with_the_model_directory(
    fake_engine: tuple[SimulationEngine, Path],
) -> None:
    _, tmp_path = fake_engine
    seen: list[tuple[Path, Path]] = []

    def runner(work_dir: Path, model_dir: Path) -> None:
        seen.append((work_dir, model_dir))
        (work_dir / "out.txt").write_text("ok\n")

    step = ProcessingStep(name="probe", outputs=("out.txt",), runner=runner)
    work_dir = tmp_path / "work"

    SimulationEngine(steps=(step,)).run(
        SimulationRequest(input=INPUT, work_dir=work_dir)
    )

    assert seen == [(work_dir, (tmp_path / "model"))]


def test_write_simulation_outputs_always_includes_json_and_csv(tmp_path: Path) -> None:
    runtime = RuntimeContext(model_dir=tmp_path, model_version="test")
    request = SimulationRequest(input=INPUT, work_dir=tmp_path)

    outputs = write_simulation_outputs(
        request=request,
        calculation=CALCULATION,
        travel_times=TRAVEL_TIMES,
        runtime=runtime,
    )

    names = {output.name for output in outputs.files}
    assert names == {
        "input",
        "runtime",
        "calculation",
        "travel_times_json",
        "travel_times_csv",
    }
    assert (tmp_path / "travel_times.csv").read_text().splitlines()[
        1
    ] == "PORT,01:00,100.0"


def test_write_simulation_outputs_includes_render_outputs_only_when_present(
    tmp_path: Path,
) -> None:
    runtime = RuntimeContext(model_dir=tmp_path, model_version="test")
    request = SimulationRequest(input=INPUT, work_dir=tmp_path)
    (tmp_path / "maxola.pdf").write_bytes(b"%PDF-1.4")

    outputs = write_simulation_outputs(
        request=request,
        calculation=CALCULATION,
        travel_times=TRAVEL_TIMES,
        runtime=runtime,
    )

    by_name = outputs.by_name()
    assert "max_height_map" in by_name
    assert "arrival_time_map" not in by_name
    assert "mareogram" not in by_name


def _flat_pacific(path: Path) -> None:
    # A half-degree ocean 4 km deep around Peru, in ETOPO's layout.
    lon = np.arange(-94.75, -60.0, 0.5)
    lat = np.arange(-29.75, 5.0, 0.5)
    path.parent.mkdir(parents=True, exist_ok=True)
    with h5py.File(path, "w") as nc:
        nc["lon"] = lon
        nc["lat"] = lat
        nc["z"] = np.full((lat.size, lon.size), -4000, dtype=np.int16)


def test_a_forecast_runs_the_tsunami_package_instead_of_the_pipeline(
    fake_engine: tuple[SimulationEngine, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    engine, tmp_path = fake_engine
    _flat_pacific(tmp_path / "model" / BATHYMETRY)
    thrust = CALCULATION.model_copy(update={"azimuth": 328.0, "dip": 18.0})
    monkeypatch.setattr(
        _FakeCalculator, "calculate_earthquake_parameters", lambda *a: thrust
    )
    work_dir = tmp_path / "work"
    work_dir.mkdir()
    events: list[str] = []

    request = SimulationRequest(input=INPUT, work_dir=work_dir, model="forecast")
    result = engine.run(request, on_progress=lambda m, d: events.append(m))

    assert not (work_dir / "a.txt").exists()
    assert "Processing forecast" in events
    names = set(result.outputs.by_name())
    assert {"max_height_grid", "arrival_time_grid", "station_records"} <= names
    assert "max_height_map" not in names
    header = json.loads((work_dir / "forecast" / "zmax.json").read_text())
    stations = json.loads((work_dir / "forecast" / "stations.json").read_text())
    assert stations["scenario"]["strike"] == 328.0
    assert stations["scenario"]["depth"] == 10_000.0
    assert stations["skipped"] == []
    # An Mw 8 thrust under 4 km of water lifts the sea by most of a metre.
    assert 0.1 < header["scale"] * (NODATA - 1) < 5.0


def test_a_forecast_without_its_bathymetry_names_the_missing_file(
    fake_engine: tuple[SimulationEngine, Path],
) -> None:
    engine, tmp_path = fake_engine
    request = SimulationRequest(input=INPUT, work_dir=tmp_path / "w", model="forecast")

    with pytest.raises(FileNotFoundError, match=r"pacific-etopo-60s\.nc"):
        engine.run(request)
