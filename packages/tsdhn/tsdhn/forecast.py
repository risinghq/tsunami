"""The forecast model: the `tsunami` package's grids in place of the PDF maps.

The legacy model runs the MATLAB port and draws PDF maps with tidemap. The
forecast runs `tsunami.scenario` on a cut of the Pacific and writes the
maximum height, the arrival time and the station records as data a web map
draws itself, and `tides.json`, the predicted tide at each station.
"""

import json
from collections.abc import Callable
from pathlib import Path

from tsdhn.domain import CalculationResponse, EarthquakeInput
from tsdhn.fault_plane import RAKE
from tsdhn.stations import load_stations
from tsdhn.tides import load_tides, station_tides
from tsunami.gauges import Gauge
from tsunami.scenario import Scenario, forecast, write

__all__ = ["BATHYMETRY", "FORECAST_DIR", "STAGES", "run_forecast"]

STAGES = ("forecast",)

# ETOPO 2022 at 60 arc-seconds from 130 E to 62 W and 60 S to 65 N, made with
# `tsunami.domain.crop`. docs/deploy.md gives its source and checksum.
BATHYMETRY = "bathy/pacific-etopo-60s.nc"

FORECAST_DIR = "forecast"


def run_forecast(
    data: EarthquakeInput,
    calculation: CalculationResponse,
    model_dir: Path,
    work_dir: Path,
    on_stage: Callable[[str], None],
) -> None:
    """Write the forecast grids and station records under `FORECAST_DIR`.

    The fault plane is the one the calculator took from the mecfoc table.
    """
    bathymetry = model_dir / BATHYMETRY
    if not bathymetry.is_file():
        raise FileNotFoundError(f"Forecast bathymetry missing: {bathymetry}")
    on_stage("forecast")
    scenario = Scenario(
        mw=data.Mw,
        lon=data.lon0,
        lat=data.lat0,
        depth=data.h * 1000.0,
        strike=calculation.azimuth,
        dip=calculation.dip,
        rake=RAKE,
    )
    stations = load_stations()
    gauges = [Gauge(s.name, s.lon, s.lat) for s in stations]
    out_dir = work_dir / FORECAST_DIR
    result = forecast(scenario, gauges, bathymetry)
    write(result, out_dir)
    tides = station_tides(data.origin, result, stations, load_tides())
    (out_dir / "tides.json").write_text(json.dumps(tides) + "\n")
