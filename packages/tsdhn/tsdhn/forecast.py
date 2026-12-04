"""The forecast model: the `tsunami` package's grids in place of the PDF maps.

The legacy pipeline runs the MATLAB port and draws PDF maps with tidemap. The
forecast runs `tsunami.scenario` on a cut of the Pacific and writes the
maximum height, the arrival time and the station records as data a web map
draws itself.
"""

from pathlib import Path

from tsdhn.calculator import load_ports
from tsdhn.domain import CalculationResponse, EarthquakeInput
from tsdhn.pipeline.types import ProcessingStep
from tsunami.gauges import Gauge
from tsunami.scenario import Scenario, forecast, write

__all__ = ["BATHYMETRY", "FORECAST_DIR", "FORECAST_OUTPUTS", "forecast_step"]

# ETOPO 2022 at 60 arc-seconds from 130 E to 62 W and 60 S to 65 N, made with
# `tsunami.domain.crop`. docs/deploy.md gives its source and checksum.
BATHYMETRY = "bathy/pacific-etopo-60s.nc"

FORECAST_DIR = "forecast"

FORECAST_OUTPUTS = tuple(
    f"{FORECAST_DIR}/{name}"
    for name in (
        "zmax.u16",
        "zmax.json",
        "arrival.u16",
        "arrival.json",
        "stations.json",
    )
)

# The mecfoc table gives a strike and a dip but no rake. Peru's large
# earthquakes are thrusts on the subduction interface.
RAKE = 90.0


def forecast_step(
    data: EarthquakeInput, calculation: CalculationResponse, model_dir: Path
) -> ProcessingStep:
    """Return the step that writes the forecast under `FORECAST_DIR`.

    The fault plane is the one the calculator took from the mecfoc table.
    """
    bathymetry = model_dir / BATHYMETRY
    if not bathymetry.is_file():
        raise FileNotFoundError(f"Forecast bathymetry missing: {bathymetry}")
    scenario = Scenario(
        mw=data.Mw,
        lon=data.lon0,
        lat=data.lat0,
        depth=data.h * 1000.0,
        strike=calculation.azimuth,
        dip=calculation.dip,
        rake=RAKE,
    )
    stations = [Gauge(port.name, port.lon, port.lat) for port in load_ports()]

    def run(work_dir: Path, _model_dir: Path) -> None:
        out_dir = work_dir / FORECAST_DIR
        out_dir.mkdir(parents=True, exist_ok=True)
        write(forecast(scenario, stations, bathymetry), out_dir)

    return ProcessingStep(name="forecast", outputs=FORECAST_OUTPUTS, runner=run)
