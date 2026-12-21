"""Model dispatch, progress and output collection."""

import json
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import h5py
import numpy as np
import pytest

from tsdhn.domain import (
    CalculationResponse,
    EarthquakeInput,
    Flood,
    Point,
    TsunamiTravelResponse,
)
from tsdhn.engine import (
    SimulationEngine,
    SimulationRequest,
    parse_output_specs,
    write_simulation_outputs,
)
from tsdhn.forecast import BATHYMETRY
from tsdhn.legacy import STAGES
from tsdhn.runtime import RuntimeContext
from tsdhn.tides import load_tides
from tsunami.gridfile import NODATA
from tsunami.tide import predict

ORIGIN = datetime(2026, 1, 1, tzinfo=UTC)
INPUT = EarthquakeInput(Mw=8.0, h=10.0, lat0=-10.0, lon0=280.0, origin=ORIGIN)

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
    arrival_times={"PORT": ORIGIN + timedelta(hours=1)},
    distances={"PORT": 100.0},
)


class _FakeCalculator:
    def __init__(self, model_dir: Path) -> None:
        self.model_dir = model_dir

    def calculate_earthquake_parameters(
        self, data: EarthquakeInput
    ) -> CalculationResponse:
        return CALCULATION

    def calculate_tsunami_travel_times(
        self, data: EarthquakeInput
    ) -> TsunamiTravelResponse:
        return TRAVEL_TIMES


def _fake_legacy(
    data: EarthquakeInput,
    model_dir: Path,
    work_dir: Path,
    on_stage: Callable[[str], None],
) -> None:
    for name in STAGES:
        on_stage(name)
    (work_dir / "maxola.pdf").write_bytes(b"%PDF-1.4")
    (work_dir / "seen.json").write_text(json.dumps([str(work_dir), str(model_dir)]))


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
    monkeypatch.setattr("tsdhn.engine.run_legacy", _fake_legacy)
    return SimulationEngine(), tmp_path


def test_run_reports_each_legacy_stage_in_order(
    fake_engine: tuple[SimulationEngine, Path],
) -> None:
    engine, tmp_path = fake_engine
    events: list[tuple[str, dict[str, Any]]] = []

    request = SimulationRequest(input=INPUT, work_dir=tmp_path / "work", model="legacy")
    result = engine.run(request, on_progress=lambda m, d: events.append((m, d)))

    assert result.calculation == CALCULATION
    assert result.travel_times == TRAVEL_TIMES
    assert "max_height_map" in result.outputs.by_name()
    assert [m for m, _ in events] == [
        "Running earthquake calculations",
        "Earthquake calculations complete",
        "Calculating tsunami travel times",
        "Tsunami calculations complete",
        *(f"Processing {name}" for name in STAGES),
        "Simulation completed successfully",
    ]
    stages = [d for m, d in events if m.startswith("Processing ")]
    assert stages[1] == {"step": "uplift", "step_index": 2, "total_steps": 7}


def test_the_legacy_model_runs_in_the_job_directory_with_the_model_directory(
    fake_engine: tuple[SimulationEngine, Path],
) -> None:
    engine, tmp_path = fake_engine
    work_dir = tmp_path / "work"

    engine.run(SimulationRequest(input=INPUT, work_dir=work_dir, model="legacy"))

    seen = json.loads((work_dir / "seen.json").read_text())
    assert seen == [str(work_dir), str(tmp_path / "model")]


def test_only_a_resumed_run_keeps_the_job_directory(
    fake_engine: tuple[SimulationEngine, Path],
) -> None:
    engine, tmp_path = fake_engine
    work_dir = tmp_path / "work"
    work_dir.mkdir()
    checkpoint = work_dir / "tsunami.checkpoint.npz"
    checkpoint.write_bytes(b"state")

    engine.run(
        SimulationRequest(input=INPUT, work_dir=work_dir, model="legacy", resume=True)
    )
    assert checkpoint.read_bytes() == b"state"

    engine.run(SimulationRequest(input=INPUT, work_dir=work_dir, model="legacy"))
    assert not checkpoint.exists()


def test_write_simulation_outputs_always_includes_json_and_csv(tmp_path: Path) -> None:
    runtime = RuntimeContext(model_dir=tmp_path, model_version="test")
    request = SimulationRequest(input=INPUT, work_dir=tmp_path, model="legacy")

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
    ] == "PORT,2026-01-01T01:00:00Z,100.0"


def test_write_simulation_outputs_includes_render_outputs_only_when_present(
    tmp_path: Path,
) -> None:
    runtime = RuntimeContext(model_dir=tmp_path, model_version="test")
    request = SimulationRequest(input=INPUT, work_dir=tmp_path, model="legacy")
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


def test_a_forecast_runs_the_tsunami_package_instead_of_the_legacy_model(
    fake_engine: tuple[SimulationEngine, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    engine, tmp_path = fake_engine
    _flat_pacific(tmp_path / "model" / BATHYMETRY)
    thrust = CALCULATION.model_copy(update={"azimuth": 328.0, "dip": 18.0})
    monkeypatch.setattr(
        _FakeCalculator, "calculate_earthquake_parameters", lambda *a: thrust
    )
    work_dir = tmp_path / "work"
    events: list[tuple[str, dict[str, Any]]] = []

    point = Point(name="Playa", lat=-12.5, lon=-77.5)
    data = INPUT.model_copy(update={"points": [point]})
    request = SimulationRequest(input=data, work_dir=work_dir, model="forecast")
    result = engine.run(request, on_progress=lambda m, d: events.append((m, d)))

    assert not (work_dir / "seen.json").exists()
    assert (
        "Processing forecast",
        {"step": "forecast", "step_index": 1, "total_steps": 1},
    ) in events
    names = set(result.outputs.by_name())
    assert {
        "max_height_grid",
        "arrival_time_grid",
        "surface_frames",
        "surface_frames_header",
        "station_records",
        "tides",
    } <= names
    assert "max_height_map" not in names
    header = json.loads((work_dir / "forecast" / "zmax.json").read_text())
    stations = json.loads((work_dir / "forecast" / "stations.json").read_text())
    assert stations["scenario"]["strike"] == 328.0
    assert stations["scenario"]["depth"] == 10_000.0
    assert stations["skipped"] == []
    # An Mw 8 thrust under 4 km of water lifts the sea by most of a metre.
    assert 0.1 < header["scale"] * (NODATA - 1) < 5.0

    tides = json.loads((work_dir / "forecast" / "tides.json").read_text())
    assert tides["origin"] == "2026-01-01T00:00:00Z"
    constants = load_tides()
    origin = np.datetime64("2026-01-01T00:00:00", "ms")
    instants = origin + np.rint(np.array(stations["time"]) * 1000).astype(
        "timedelta64[ms]"
    )
    # A point is recorded like a station but has no gauge, so no tide.
    *records, playa = stations["stations"]
    assert playa["name"] == "Playa"
    assert playa["arrival"] is not None
    assert "Playa" not in {tide["name"] for tide in tides["stations"]}
    reached = 0
    for record, tide in zip(records, tides["stations"], strict=True):
        assert tide["name"] == record["name"]
        gauge = constants[tide["gauge"]]
        assert tide["mhw"] == round(gauge.mhw, 3)
        assert tide["series"] == pytest.approx(
            predict(gauge.constants, instants), abs=1e-3
        )
        predicted, mhw = tide["levels"]["predicted"], tide["levels"]["mhw"]
        total = np.array(tide["series"]) + np.array(record["series"])
        assert predicted["highest"] == pytest.approx(total.max(), abs=2e-3)
        assert mhw["highest"] == pytest.approx(gauge.mhw + record["peak"], abs=2e-3)
        if record["arrival"] is None:
            assert predicted["arrival"] is None
            assert mhw["arrival"] is None
            continue
        reached += 1
        assert mhw["arrival"] == tide["mhw"]
        at = origin + np.timedelta64(round(record["arrival"] * 1000), "ms")
        assert predicted["arrival"] == pytest.approx(
            predict(gauge.constants, np.array([at]))[0], abs=1e-3
        )
    assert reached > 0


def test_a_forecast_without_its_bathymetry_names_the_missing_file(
    fake_engine: tuple[SimulationEngine, Path],
) -> None:
    engine, tmp_path = fake_engine
    request = SimulationRequest(input=INPUT, work_dir=tmp_path / "w", model="forecast")

    with pytest.raises(FileNotFoundError, match=r"pacific-etopo-60s\.nc"):
        engine.run(request)


def test_a_flood_is_a_second_stage_that_only_a_forecast_has(
    fake_engine: tuple[SimulationEngine, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    engine, tmp_path = fake_engine
    flood = Flood(coast="callao", terrain="glo30")
    data = INPUT.model_copy(update={"flood": flood})
    with pytest.raises(ValueError, match="only a forecast floods"):
        engine.run(
            SimulationRequest(input=data, work_dir=tmp_path / "w", model="legacy")
        )

    calls: list[str] = []
    monkeypatch.setattr("tsdhn.engine.require_flood", lambda *_: calls.append("check"))
    monkeypatch.setattr("tsdhn.engine.run_forecast", lambda *_: calls.append("run"))
    monkeypatch.setattr("tsdhn.engine.run_inundation", lambda *args: args[-1](0.25))
    events: list[dict[str, Any]] = []
    request = SimulationRequest(input=data, work_dir=tmp_path / "w", model="forecast")
    engine.run(request, on_progress=lambda _, details: events.append(details))

    assert calls == ["check", "run"]
    stage = {"step": "inundation", "step_index": 2, "total_steps": 2}
    flooding = [details for details in events if details.get("step") == "inundation"]
    assert flooding == [stage, {**stage, "fraction": 0.25}]


def test_a_flood_job_floods_the_coast_without_the_wave(
    fake_engine: tuple[SimulationEngine, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    engine, tmp_path = fake_engine
    with pytest.raises(ValueError, match="needs an input that floods"):
        engine.run(
            SimulationRequest(
                input=INPUT, work_dir=tmp_path / "w", model="forecast", job="flood"
            )
        )

    calls: list[str] = []
    monkeypatch.setattr("tsdhn.engine.require_flood", lambda *_: calls.append("check"))
    monkeypatch.setattr("tsdhn.engine.run_forecast", lambda *_: calls.append("wave"))
    monkeypatch.setattr("tsdhn.engine.run_inundation", lambda *_: calls.append("flood"))
    data = INPUT.model_copy(update={"flood": Flood(coast="callao", terrain="glo30")})
    work_dir = tmp_path / "w"
    events: list[dict[str, Any]] = []
    request = SimulationRequest(
        input=data, work_dir=work_dir, model="forecast", job="flood"
    )
    result = engine.run(request, on_progress=lambda _, details: events.append(details))

    assert calls == ["check", "flood"]
    assert result.travel_times is None
    assert {"step": "inundation", "step_index": 1, "total_steps": 1} in events
    assert set(result.outputs.by_name()) == {
        "flood_grid",
        "flood_grid_header",
        "flood_summary",
    }
    assert not (work_dir / "input.json").exists()


def test_output_catalogue_rejects_a_repeated_file_name() -> None:
    entry = {
        "content_type": "application/json",
        "required": False,
        "storage": "object",
        "job": "wave",
    }
    entries = [
        {**entry, "name": "a", "path": "a/grid.json"},
        {**entry, "name": "b", "path": "b/grid.json"},
    ]
    with pytest.raises(ValueError, match="repeats a file name"):
        parse_output_specs(entries)
