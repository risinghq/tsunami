import dataclasses
import json
import shutil
from pathlib import Path

import numpy as np
import pytest
from pisco_grid import pisco_ocean

from tsunami.domain import read_elevation
from tsunami.events.catalogue import EVENTS
from tsunami.events.joint import main, rows
from tsunami.gauges import Gauge
from tsunami.initial import surface
from tsunami.propagation import propagate
from tsunami.source import read_plane

DATA = Path(__file__).parent / "data"
PISCO = Path(__file__).parents[1] / "tsunami/events/bodywave/pisco2007"


def _plane(tmp_path: Path) -> Path:
    # bodywave's Pisco plane cut to 3 cells along strike by 2 down dip, 100 km
    # wide so the half-degree test grid resolves each cell's uplift.
    text = (PISCO / "event.toml").read_text()
    text = text.replace(
        "strike_axis = { count = 10, reference = 8, spacing = 25 }",
        "strike_axis = { count = 3, reference = 2, spacing = 100 }",
    ).replace(
        "dip_axis = { count = 6, reference = 3, spacing = 25 }",
        "dip_axis = { count = 2, reference = 1, spacing = 100 }",
    )
    event = tmp_path / "plane" / "event.toml"
    event.parent.mkdir()
    event.write_text(text)
    shutil.copy(PISCO / "structure.toml", event.parent / "structure.toml")
    return event


def test_rows_combine_into_the_record_of_any_slip_and_rake(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    ocean = pisco_ocean(tmp_path / "etopo.nc")
    cache = tmp_path / "cache" / "pisco2007"
    cache.mkdir(parents=True)
    shutil.copy(DATA / "pisco_runups.json", cache / "runups.json")
    shutil.copy(DATA / "32401t2007.txt.gz", cache / "32401t2007.txt.gz")
    plane = _plane(tmp_path)
    out = tmp_path / "rows.json"

    main(
        [
            "pisco2007",
            "--plane",
            str(plane),
            "--bathymetry",
            str(ocean),
            "--cache",
            str(tmp_path / "cache"),
            "--step",
            "30",
            "--out",
            str(out),
        ]
    )

    written = json.loads(out.read_text())
    assert written["record"] == "dart:32401"
    assert (written["strike_count"], written["dip_count"]) == (3, 2)
    # bodywave adds the record of slip s at rake r on cell n as
    # s cos(r) rake0[n] + s sin(r) rake90[n]. That sum must equal a run of it.
    slip = np.array([1.0, 4.0, 2.0, 0.0, 3.0, 5.0])
    rake = np.radians([90.0, 63.0, 40.0, 75.0, 110.0, 60.0])
    combined = (slip * np.cos(rake)) @ np.array(written["rake0"]) + (
        slip * np.sin(rake)
    ) @ np.array(written["rake90"])
    event = EVENTS["pisco2007"]
    grid = read_elevation(ocean, *event.domain, step=0.5)
    model = [
        dataclasses.replace(cell, slip=s, rake=r)
        for cell, s, r in zip(
            read_plane(plane).cells(0.0), slip, np.degrees(rake), strict=True
        )
    ]
    gauge = written["gauge"]
    run = propagate(
        grid,
        surface(grid, model),
        event.hours * 3600.0,
        [Gauge(gauge["name"], gauge["lon"], gauge["lat"])],
    )
    samples = len(written["observed"])
    time = written["start"] + written["interval"] * np.arange(samples)
    # The buoy records the sea from its level at the origin, which the
    # uplift's tail has already lowered.
    assert abs(run.gauges[0, 0]) > 1e-3
    expected = run.gauges[np.isin(run.time, time), 0] - run.gauges[0, 0]
    assert np.abs(expected).max() > 1e-3
    np.testing.assert_allclose(combined, expected, atol=1e-6)
    # The window opens after the record's seismic spikes, minutes after the
    # origin, and holds the record on every sample.
    assert written["start"] > 10 * 60.0
    assert np.isfinite(written["observed"]).all()
    assert abs(np.mean(written["observed"])) < 1e-5
    assert capsys.readouterr().out.startswith(f"6 cells, {samples} samples from ")


def test_an_event_without_exactly_one_record_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="records, not one"):
        rows(EVENTS["maule2010"], tmp_path / "event.toml", tmp_path, tmp_path)
