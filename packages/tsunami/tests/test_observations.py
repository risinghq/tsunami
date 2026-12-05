import gzip
import json
import math
from pathlib import Path
from urllib.error import URLError

import numpy as np
import pytest

from tsunami.observations import (
    Kind,
    Series,
    compare,
    detide,
    fetch,
    read_dart,
    read_ioc,
    read_readings,
    utc,
)
from tsunami.observations.detide import CONSTITUENTS

DATA = Path(__file__).parent / "data"


@pytest.mark.parametrize("packed", [True, False], ids=["gzip", "plain"])
def test_a_dart_file_keeps_the_finest_reading_at_each_instant(
    packed: bool, tmp_path: Path
) -> None:
    # Buoy 32401 around the 2007 Pisco earthquake (23:40 UTC): 15-minute
    # rows, some of them 9999 gaps, under a 1-minute run and 15 s samples
    # while the seismic waves pass. Four hours hold 252 distinct instants.
    path = DATA / "32401t2007.txt.gz"
    if not packed:
        path = tmp_path / "32401t2007.txt"
        path.write_bytes(gzip.decompress((DATA / "32401t2007.txt.gz").read_bytes()))

    series = read_dart(path)

    assert series.time.size == 252
    assert series.height.max() < 4900.0
    at = dict(zip(series.time, series.height, strict=True))
    assert at[utc("2007-08-15T23:00:00")] == 4881.476  # 1-minute over 15-minute
    assert at[utc("2007-08-15T23:44:00")] == 4881.742  # 15 s over 1-minute
    assert at[utc("2007-08-16T00:30:00")] == 4881.724  # value over a gap
    minute = series.window(utc("2007-08-15T23:43:00"), utc("2007-08-15T23:44:00"))
    assert minute.time.size == 5


def test_an_ioc_record_reads_one_sea_level_sensor(tmp_path: Path) -> None:
    readings = [
        {"slevel": 1.21, "stime": "2014-04-01 23:47:00", "sensor": "prs"},
        {"slevel": 13.2, "stime": "2014-04-01 23:45:00", "sensor": "bat"},
        {"slevel": 1.20, "stime": "2014-04-01 23:46:00", "sensor": "prs"},
        {"slevel": 1.20, "stime": "2014-04-01 23:46:00", "sensor": "prs"},
        {"slevel": None, "stime": "2014-04-01 23:48:00", "sensor": "prs"},
        {"slevel": 2.95, "stime": "2014-04-01 23:46:00", "sensor": "rad"},
    ]
    path = tmp_path / "iqui.json"
    path.write_text(json.dumps(readings))

    series = read_ioc(path, "prs")

    np.testing.assert_array_equal(
        series.time, [utc("2014-04-01T23:46:00"), utc("2014-04-01T23:47:00")]
    )
    np.testing.assert_array_equal(series.height, [1.20, 1.21])
    with pytest.raises(ValueError, match=r"found \['bat', 'prs', 'rad'\]"):
        read_ioc(path, "enc")


def test_ncei_gauge_readings_carry_arrival_height_and_period(tmp_path: Path) -> None:
    # Readings of event 3168 (Pisco 2007, 15 August 23:40 UTC); LA PUNTA is
    # an eyewitness run-up, not an instrument.
    readings = {r.name: r for r in read_readings(DATA / "pisco_runups.json")}

    assert set(readings) == {
        "ARICA",
        "SANTA BARBARA, CA",
        "D32401 BPR, W-SW OF ARICA, CHILE",
        "CALLAO LA PUNTA",
    }
    callao = readings["CALLAO LA PUNTA"]
    assert (callao.kind, callao.arrival) == (Kind.TIDE_GAUGE, utc("2007-08-16T00:34"))
    assert (callao.height, callao.period) == (1.08, 1200.0)
    dart = readings["D32401 BPR, W-SW OF ARICA, CHILE"]
    assert (dart.kind, dart.arrival, dart.height) == (
        Kind.DART,
        utc("2007-08-16T00:41"),
        0.05,
    )
    assert math.isnan(dart.period)
    assert np.isnat(readings["SANTA BARBARA, CA"].arrival)
    assert readings["ARICA"].first_motion == "R"

    late: dict[str, object] = {
        "year": 2010,
        "month": 12,
        "day": 31,
        "arrDay": 1,
        "arrHour": 2,
    }
    late |= {"arrMin": 5, "locationName": "X", "latitude": 0, "longitude": 0}
    late |= {"typeMeasurementId": 2, "runupHt": None}
    path = tmp_path / "late.json"
    path.write_text(json.dumps({"items": [late]}))
    (reading,) = read_readings(path)
    assert reading.arrival == utc("2011-01-01T02:05")
    assert math.isnan(reading.height)


def _tide(seconds: np.ndarray) -> np.ndarray:
    # Amplitudes and phases of a Pacific tide; P1 is too close to K1 to
    # separate within 182 days, so every record leaves it to K1.
    waves = {"M2": (0.26, 0.3), "K1": (0.16, 1.1), "S2": (0.08, 2.0)}
    waves |= {"O1": (0.11, 0.4), "N2": (0.06, 1.5), "P1": (0.05, 0.9)}
    return sum(
        (
            a * np.cos(2 * np.pi * seconds / (3600 * CONSTITUENTS[k]) - phase)
            for k, (a, phase) in waves.items()
        ),
        start=np.zeros_like(seconds),
    )


@pytest.mark.parametrize(("days", "tolerance"), [(30, 0.01), (3, 0.02)])
def test_detiding_leaves_the_wave_under_the_excluded_window(
    days: int, tolerance: float
) -> None:
    start = utc("2014-03-20T00:00:00")
    seconds = np.arange(0.0, days * 86400.0, 60.0)
    onset = seconds[seconds.size // 2]
    after = seconds - onset
    wave = (
        0.5 * np.sin(2 * np.pi * after / 1200) * np.exp(-(((after - 1800) / 900) ** 2))
    )
    wave[after < 0] = 0.0
    record = Series(
        time=start + seconds.astype("timedelta64[s]"),
        height=_tide(seconds) + wave + 1.4 + 2e-8 * seconds,
    )
    begin = record.time[seconds.size // 2]

    residual = detide(record, exclude=(begin, begin + np.timedelta64(4 * 3600, "s")))

    inside = (after >= 0) & (after <= 4 * 3600)
    assert np.abs(residual.height - wave)[inside].max() < tolerance


def test_compare_finds_a_late_half_height_model() -> None:
    # The model is the observed wave halved and 120 s late, sampled every
    # 30 s where the gauge samples every 15 s.
    def wave(t: np.ndarray) -> np.ndarray:
        after = t - 1000.0
        return np.where(
            after > 0,
            0.4 * np.sin(2 * np.pi * after / 900) * np.exp(-after / 2000),
            0.0,
        )

    t_obs = np.arange(0.0, 7200.0, 15.0)
    t_model = np.arange(0.0, 7200.0, 30.0)

    result = compare(
        t_obs, wave(t_obs), t_model, 0.5 * wave(t_model - 120.0), 0.0, 6000.0
    )

    assert result.lag == 120.0
    assert result.correlation > 0.999
    assert result.peak_model / result.peak_observed == pytest.approx(0.5, rel=0.02)
    assert 1000.0 < result.arrival_observed <= 1015.0
    assert 120.0 <= result.arrival_model - result.arrival_observed <= 150.0
    observed = wave(t_obs[t_obs <= 6000])
    assert result.rms == pytest.approx(0.5 * np.sqrt(np.mean(observed**2)), rel=0.05)

    quiet = compare(
        t_obs, wave(t_obs), t_model, wave(t_model), 0.0, 6000.0, threshold=1.0
    )
    assert math.isnan(quiet.arrival_observed)
    assert math.isnan(quiet.arrival_model)


def test_fetch_downloads_once_and_leaves_nothing_on_failure(tmp_path: Path) -> None:
    source = tmp_path / "source.txt"
    source.write_text("first")
    cache = tmp_path / "cache" / "file.txt"

    assert fetch(source.as_uri(), cache).read_text() == "first"
    source.write_text("second")
    assert fetch(source.as_uri(), cache).read_text() == "first"

    with pytest.raises(URLError, match="No such file"):
        fetch((tmp_path / "missing.txt").as_uri(), tmp_path / "cache" / "missing.txt")
    assert sorted(p.name for p in cache.parent.iterdir()) == ["file.txt"]
    with pytest.raises(ValueError, match="not an https or file URL"):
        fetch("ftp://example.org/file.txt", tmp_path / "other.txt")


def test_a_series_needs_matching_increasing_instants() -> None:
    time = np.array([utc("2007-08-16T00:00"), utc("2007-08-16T00:01")])
    with pytest.raises(ValueError, match="match"):
        Series(time=time, height=np.zeros(3))
    with pytest.raises(ValueError, match="increase"):
        Series(time=time[::-1], height=np.zeros(2))
