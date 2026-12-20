from datetime import UTC, datetime
from pathlib import Path

import pytest

from tsdhn.domain import CalculationResponse, EarthquakeInput
from tsdhn.forecast import reaches, run_forecast, scenario_of


@pytest.mark.parametrize(
    ("place", "lon", "lat"),
    [
        ("Aleutians", 177.15, 51.77),
        ("Japan Trench", 142.4, 38.3),
        ("Tonga", -175.0, -20.0),
        ("Chile", -72.0, -36.0),
        ("Panama", -80.8, 7.6),
    ],
)
def test_the_bathymetry_reaches_pacific_sources(
    place: str, lon: float, lat: float
) -> None:
    assert reaches(lon, lat), place


@pytest.mark.parametrize(
    ("place", "lon", "lat"),
    [
        ("west of the grid", 132.0, 0.0),
        ("Caribbean", -65.0, 15.0),
        ("Bering Strait", -170.0, 63.0),
        ("Southern Ocean", -100.0, -58.0),
    ],
)
def test_the_bathymetry_misses_sources_off_its_edges(
    place: str, lon: float, lat: float
) -> None:
    assert not reaches(lon, lat), place


def test_a_forecast_outside_the_bathymetry_is_refused(tmp_path: Path) -> None:
    data = EarthquakeInput(
        Mw=8.0, h=10.0, lat0=15.0, lon0=-65.0, origin=datetime.now(UTC)
    )
    calculation = CalculationResponse.model_construct(azimuth=328.0, dip=18.0)

    with pytest.raises(ValueError, match="does not reach"):
        run_forecast(
            data, scenario_of(data, calculation), tmp_path, tmp_path, lambda _: None
        )
