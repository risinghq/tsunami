"""A finished wave run with one document output and one stored file."""

from datetime import UTC, datetime
from pathlib import Path

from tsdhn.domain import CalculationResponse, TsunamiTravelResponse
from tsdhn.engine import SimulationResult
from tsdhn.outputs import OutputFile, SimulationOutputs
from tsdhn.runtime import RuntimeContext

TRAVEL_TIMES_CSV = "port,minutes\n"

_CALCULATION = CalculationResponse(
    length=180.0,
    width=90.0,
    dislocation=5.5,
    seismic_moment=5.0e21,
    tsunami_warning="Genera un tsunami grande",
    distance_to_coast=40.0,
    azimuth=330.0,
    dip=18.0,
    epicenter_location="mar",
    rectangle_parameters={"L1": 180.0, "W1": 90.0},
    rectangle_corners=[{"lat": -12.0, "lon": -77.5}],
)
_TRAVEL_TIMES = TsunamiTravelResponse(
    arrival_times={"Callao": datetime(2026, 12, 1, 12, 5, tzinfo=UTC)},
    distances={"Callao": 60.0},
)


def finished_run(root: Path) -> SimulationResult:
    files = []
    for name, path, content in (
        ("input", "input.json", '{"Mw": 8.4}'),
        ("travel_times_csv", "travel_times.csv", TRAVEL_TIMES_CSV),
    ):
        (root / path).write_text(content, encoding="utf-8")
        files.append(OutputFile(name, root / path, "application/octet-stream"))
    return SimulationResult(
        calculation=_CALCULATION,
        travel_times=_TRAVEL_TIMES,
        runtime=RuntimeContext(model_dir=root, model_version="test"),
        outputs=SimulationOutputs(root=root, files=tuple(files)),
    )
