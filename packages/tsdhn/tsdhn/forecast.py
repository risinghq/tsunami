"""The forecast model: the `tsunami` package's grids in place of the PDF maps.

The legacy model runs the MATLAB port and draws PDF maps with tidemap. The
forecast runs `tsunami.scenario` on a cut of the Pacific and writes the
maximum height, the arrival time and the station records as data a web map
draws itself, and `tides.json`, the predicted tide at each station.
"""

import json
from collections.abc import Callable
from pathlib import Path

from tsdhn.domain import CalculationResponse, EarthquakeInput, Point
from tsdhn.fault_plane import RAKE
from tsdhn.stations import Station, load_stations
from tsdhn.tides import load_tides, station_tides
from tsunami.gauges import Gauge
from tsunami.scenario import Scenario, forecast, window, write

__all__ = [
    "BATHYMETRY",
    "FORECAST_DIR",
    "STAGES",
    "reaches",
    "run_forecast",
    "scenario_of",
]

STAGES = ("forecast",)

# ETOPO 2022 at 60 arc-seconds from 130 E to 62 W and 60 S to 65 N, made with
# `tsunami.domain.crop`. docs/deploy.md gives its source and checksum.
BATHYMETRY = "bathy/pacific-etopo-60s.nc"
# BATHYMETRY's west, east, south and north edges, east longitudes in 0..360.
EXTENT = (130.0, 298.0, -60.0, 65.0)

FORECAST_DIR = "forecast"


def reaches(lon: float, lat: float) -> bool:
    """Whether the domain around a source at lon, lat and the stations fits
    inside BATHYMETRY."""
    west, east, south, north = EXTENT
    source = Scenario(
        mw=0.0, lon=lon % 360.0, lat=lat, depth=0.0, strike=0.0, dip=0.0, rake=0.0
    )
    gauges = [Gauge(s.name, s.lon, s.lat) for s in load_stations()]
    box = window(source, gauges, 1.0)
    return (
        west <= box.west
        and box.east <= east
        and south <= box.south
        and box.north <= north
    )


def scenario_of(data: EarthquakeInput, calculation: CalculationResponse) -> Scenario:
    """The earthquake both the forecast and a flood run.

    The strike and dip are the calculator's: the input's mechanism, or the
    mecfoc table's. The table gives no rake, so it thrusts.
    """
    return Scenario(
        mw=data.Mw,
        lon=data.lon0,
        lat=data.lat0,
        depth=data.h * 1000.0,
        strike=calculation.azimuth,
        dip=calculation.dip,
        rake=RAKE if data.mechanism is None else data.mechanism.rake,
    )


def run_forecast(
    data: EarthquakeInput,
    scenario: Scenario,
    model_dir: Path,
    work_dir: Path,
    on_stage: Callable[[str], None],
) -> None:
    """Write the forecast grids and station records under `FORECAST_DIR`."""
    if not reaches(data.lon0, data.lat0):
        raise ValueError(
            f"the forecast bathymetry does not reach {data.lat0}, {data.lon0}"
        )
    bathymetry = model_dir / BATHYMETRY
    if not bathymetry.is_file():
        raise FileNotFoundError(f"Forecast bathymetry missing: {bathymetry}")
    on_stage("forecast")
    stations = load_stations()
    places: list[Station | Point] = [*stations, *data.points]
    gauges = [Gauge(p.name, p.lon, p.lat) for p in places]
    out_dir = work_dir / FORECAST_DIR
    result = forecast(scenario, gauges, bathymetry)
    write(result, out_dir)
    tides = station_tides(data.origin, result, stations, load_tides())
    (out_dir / "tides.json").write_text(json.dumps(tides) + "\n")
