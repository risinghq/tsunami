import json
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from pisco_grid import pisco_ocean

from tsunami.gauges import Gauge
from tsunami.scenario import Scenario, duration, forecast, window, write
from tsunami.scenario.__main__ import main

PISCO = Scenario(mw=8.0, lon=-76.6, lat=-13.4, depth=39e3, strike=324.0, dip=18.0)


def _read(stem: Path) -> tuple[dict[str, Any], np.ndarray]:
    header = json.loads(stem.with_suffix(".json").read_text())
    values = np.frombuffer(stem.with_suffix(".u16").read_bytes(), dtype="<u2")
    return header, values.reshape(header["height"], header["width"])


def test_a_forecast_writes_grids_and_station_records(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # Two stations at sea west of the synthetic coast and one 400 km inland,
    # which no sea cell within three cells can record.
    stations = tmp_path / "stations.json"
    stations.write_text(
        json.dumps(
            [
                {"name": "Callao", "lon": -77.3, "lat": -12.1},
                {"name": "Arica", "lon": -71.5, "lat": -18.5},
                {"name": "Cusco", "lon": -68.0, "lat": -13.5},
            ]
        )
    )
    out = tmp_path / "forecast"
    main(
        [
            "--mw", "8.0", "--lon", "-76.6", "--lat", "-13.4", "--depth", "39",
            "--strike", "324", "--dip", "18",
            "--stations", str(stations),
            "--bathymetry", str(pisco_ocean(tmp_path / "etopo.nc")),
            "--hours", "1",
            "--out", str(out),
        ]
    )  # fmt: skip

    assert "skipped Cusco" in capsys.readouterr().out
    zmax_header, zmax = _read(out / "zmax")
    arrival_header, arrival = _read(out / "arrival")
    assert zmax_header["unit"] == "m"
    assert zmax.shape == arrival.shape
    # Rows run from north to south: the top row is the domain's north edge,
    # and land east of 71 W holds no data in either grid.
    assert zmax_header["north"] > zmax_header["south"]
    lon = np.linspace(zmax_header["west"], zmax_header["east"], zmax.shape[1])
    land = lon > -71.0
    assert (zmax[:, land] == 65535).all()
    assert (arrival[:, land] == 65535).all()
    # The highest sea is over the source, and the wave reaches the source's
    # cells first.
    lat = np.linspace(zmax_header["north"], zmax_header["south"], zmax.shape[0])
    row = int(np.argmin(np.abs(lat - PISCO.lat)))
    col = int(np.argmin(np.abs(lon - PISCO.lon)))
    peak = np.unravel_index(np.argmax(np.where(zmax == 65535, 0, zmax)), zmax.shape)
    assert abs(int(peak[0]) - row) <= 2
    assert abs(int(peak[1]) - col) <= 2
    assert arrival[row, col] * arrival_header["scale"] < 60.0

    # The timelapse starts at the origin with the uplift over the source and
    # holds a frame at least every five minutes of the hour. Land is no data.
    frames_header = json.loads((out / "frames.json").read_text())
    count, height, width = (frames_header[k] for k in ("count", "height", "width"))
    raw = np.frombuffer((out / "frames.i8").read_bytes(), dtype="i1")
    frames = raw.reshape(count, height, width)
    assert frames_header["time"] == [300.0 * i for i in range(13)]
    frame_lon = np.linspace(frames_header["west"], frames_header["east"], width)
    assert (frames[:, :, frame_lon > -71.0] == -128).all()
    first = np.where(frames[0] == -128, 0, frames[0]).astype(float)
    top = np.unravel_index(np.argmax(np.abs(first)), first.shape)
    frame_lat = np.linspace(frames_header["north"], frames_header["south"], height)
    assert abs(frame_lat[top[0]] - PISCO.lat) < 0.5
    assert abs(frame_lon[top[1]] - PISCO.lon) < 0.5
    assert abs(first[top]) == 127
    # By the hour's end the wave has left the source and lowered it.
    last = np.where(frames[-1] == -128, 0, frames[-1]).astype(float)
    assert abs(last[top]) < 0.5 * abs(first[top])

    document = json.loads((out / "stations.json").read_text())
    assert document["skipped"] == ["Cusco"]
    assert document["time"][-1] == 3600.0
    callao, arica = document["stations"]
    assert callao["name"] == "Callao"
    assert arica["name"] == "Arica"
    assert len(callao["series"]) == len(document["time"])
    # Each record starts from its level at the origin. Callao, 150 km from the
    # source, sees the wave before Arica, 700 km away.
    assert callao["series"][0] == 0.0
    assert callao["peak"] > 0.05
    assert callao["arrival"] < (arica["arrival"] or float("inf"))
    # The scaling laws agree at Mw 8.0, so no second rupture runs.
    assert callao["range"] is None


def test_a_great_earthquake_gives_each_station_a_range_of_peaks(
    tmp_path: Path,
) -> None:
    great = Scenario(mw=9.0, lon=-76.6, lat=-13.4, depth=39e3, strike=324, dip=18)
    # Arica lies beyond both ruptures, so neither lifts its tide gauge.
    arica = Gauge("Arica", -71.5, -18.5)
    bathymetry = pisco_ocean(tmp_path / "etopo.nc")
    write(forecast(great, [arica], bathymetry, seconds=2 * 3600.0), tmp_path)

    station = json.loads((tmp_path / "stations.json").read_text())["stations"][0]
    low, high = station["range"]
    assert 0.0 < low < high
    assert station["peak"] in (low, high)


def test_the_domain_takes_the_finest_step_that_fits_and_the_short_way() -> None:
    # A source off Japan and a station in Peru: the box runs east across the
    # antimeridian, not west across Asia and the Atlantic.
    japan = Scenario(mw=9.0, lon=142.4, lat=38.3, depth=24e3, strike=193, dip=14)
    callao = Gauge("Callao", -77.15, -12.05)
    box = window(japan, [callao], native=1 / 60)
    assert box.west == pytest.approx(137.4)
    assert box.east == pytest.approx(287.85)
    assert box.step * 60 == pytest.approx(4.0)
    near = window(PISCO, [callao], native=1 / 60)
    assert near.step * 60 == pytest.approx(1.0)


def test_the_run_lasts_past_the_first_wave_at_the_farthest_station() -> None:
    callao = Gauge("Callao", -77.15, -12.05)
    arica = Gauge("Arica", -70.32, -18.48)
    # Arica lies 5.1 degrees south and 6.3 east of the source, 877 km away.
    # At 198 m/s the first wave takes 74 min.
    seconds = duration(PISCO, [callao, arica])
    assert seconds - 3 * 3600.0 == pytest.approx(877e3 / 198.06, rel=0.002)
