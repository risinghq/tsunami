"""The files a run leaves behind and which of them a job hands over."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from tsdhn.domain import CalculationResponse, EarthquakeInput, TsunamiTravelResponse
from tsdhn.outputs import (
    collect_outputs,
    parse_output_specs,
    write_provenance,
    write_records,
)

ORIGIN = datetime(2026, 1, 1, tzinfo=UTC)


def write_run(root: Path) -> None:
    write_records(
        root,
        data=EarthquakeInput(Mw=8.0, h=10.0, lat0=-10.0, lon0=280.0, origin=ORIGIN),
        calculation=CalculationResponse(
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
        ),
        travel_times=TsunamiTravelResponse(
            arrival_times={"PORT": ORIGIN + timedelta(hours=1)},
            distances={"PORT": 100.0},
        ),
    )
    write_provenance(root, "wave", {"model_version": "test", "data": {}})


def test_records_are_the_outputs_of_a_run_without_maps(tmp_path: Path) -> None:
    write_run(tmp_path)

    outputs = collect_outputs(tmp_path, ["wave"])

    assert {output.name for output in outputs.files} == {
        "input",
        "runtime",
        "calculation",
        "travel_times_json",
        "travel_times_csv",
    }
    rows = (tmp_path / "travel_times.csv").read_text().splitlines()
    assert rows[1] == "PORT,2026-01-01T01:00:00Z,100.0"


def test_a_map_is_listed_only_when_the_run_drew_it(tmp_path: Path) -> None:
    write_run(tmp_path)
    (tmp_path / "maxola.pdf").write_bytes(b"%PDF-1.4")

    names = {output.name for output in collect_outputs(tmp_path, ["wave"]).files}

    assert "max_height_map" in names
    assert not names & {"arrival_time_map", "mareogram"}


def test_two_outputs_cannot_share_a_file_name() -> None:
    entry = {
        "content_type": "application/json",
        "required": False,
        "storage": "object",
        "job": "wave",
    }

    with pytest.raises(ValueError, match="repeats a file name"):
        parse_output_specs(
            [
                {**entry, "name": "a", "path": "a/grid.json"},
                {**entry, "name": "b", "path": "b/grid.json"},
            ]
        )
