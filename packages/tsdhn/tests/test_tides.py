"""The tide fitted to the IOC gauges and predicted at the stations."""

import json
from pathlib import Path

import numpy as np
import pytest
from typer.testing import CliRunner

import tsdhn.cli.main as cli_module
from tsdhn.stations import Station, load_stations
from tsdhn.tides import load_tides
from tsunami.tide import Constituent, mean_high_water, predict

TIDE = {
    "M2": Constituent(0.30, 250.0),
    "K1": Constituent(0.15, 210.0),
    "S2": Constituent(0.10, 290.0),
}

START = np.datetime64("2025-01-01T00:00:00")


def _write_chunk(cache: Path, code: str, rad: np.ndarray, prs: np.ndarray) -> None:
    time = START + np.arange(rad.size) * np.timedelta64(600, "s")
    readings = [
        {"stime": str(t).replace("T", " "), "sensor": sensor, "slevel": float(h)}
        for sensor, heights in (("rad", rad), ("prs", prs))
        for t, h in zip(time, heights, strict=True)
    ]
    cache.mkdir(parents=True, exist_ok=True)
    (cache / f"{code}-2025-01-01.json").write_text(json.dumps(readings))


def _station(name: str, gauge: str) -> Station:
    return Station(
        name=name, lon=-77.0, lat=-12.0, code=name, gauge=gauge, active=False
    )


def test_the_fit_takes_the_sensor_that_records_the_tide(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # 40 days at 10 minutes. At "dead" the radar reports a flat line and the
    # pressure sensor the tide; at "good" both report it, and the radar's
    # noise is smaller. Spikes of 3 m on "good"'s radar stay out of the fit.
    rng = np.random.default_rng(1)
    count = 40 * 144
    tide = predict(TIDE, START + np.arange(count) * np.timedelta64(600, "s"))
    flat = 2.0 + rng.normal(0.0, 0.005, count)
    spiky = 1.0 + tide + rng.normal(0.0, 0.02, count)
    spiky[::500] += 3.0
    cache = tmp_path / "cache"
    _write_chunk(cache, "dead", flat, 5.0 + tide + rng.normal(0.0, 0.05, count))
    _write_chunk(cache, "good", spiky, 5.0 + tide + rng.normal(0.0, 0.05, count))
    stations = [_station("A", "dead"), _station("B", "good"), _station("C", "good")]
    monkeypatch.setattr(cli_module, "load_stations", lambda: stations)
    out = tmp_path / "tides.json"

    result = CliRunner().invoke(
        cli_module.app,
        [
            "tides", "fit", "--start", "2025-01-01", "--days", "40",
            "--cache", str(cache), "--out", str(out),
        ],
    )  # fmt: skip

    assert result.exit_code == 0, result.output
    tides = load_tides(out)
    assert set(tides) == {"dead", "good"}
    assert tides["dead"].sensor == "prs"
    assert tides["good"].sensor == "rad"
    assert tides["good"].rms == pytest.approx(0.02, abs=0.003)
    for gauge in tides.values():
        for name, truth in TIDE.items():
            assert gauge.constants[name].amplitude == pytest.approx(
                truth.amplitude, abs=0.01
            )
        assert gauge.mhw == pytest.approx(mean_high_water(TIDE), abs=0.01)


def test_a_gauge_with_no_sea_level_reading_stops_the_fit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cache = tmp_path / "cache"
    cache.mkdir()
    (cache / "gone-2025-01-01.json").write_text("[]")
    monkeypatch.setattr(cli_module, "load_stations", lambda: [_station("A", "gone")])

    result = CliRunner().invoke(
        cli_module.app,
        ["tides", "fit", "--start", "2025-01-01", "--days", "40",
         "--cache", str(cache), "--out", str(tmp_path / "tides.json")],
    )  # fmt: skip

    assert isinstance(result.exception, ValueError)
    assert "no sea-level readings for gone" in str(result.exception)
    assert not (tmp_path / "tides.json").exists()


def test_every_station_gauge_has_packaged_constants() -> None:
    tides = load_tides()

    assert {s.gauge for s in load_stations()} <= set(tides)
    assert all(0.1 < t.mhw < 1.0 for t in tides.values())
