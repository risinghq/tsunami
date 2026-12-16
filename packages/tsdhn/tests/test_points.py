from datetime import UTC, datetime
from typing import Any

import pytest
from pydantic import ValidationError

from tsdhn.domain import EarthquakeInput

ORIGIN = datetime(2026, 8, 5, 12, 34, tzinfo=UTC)


def _input(points: list[dict[str, Any]]) -> EarthquakeInput:
    return EarthquakeInput.model_validate(
        {
            "Mw": 8.8,
            "h": 20,
            "lat0": -12.0,
            "lon0": -77.0,
            "origin": ORIGIN,
            "points": points,
        }
    )


def _point(
    name: str = "Playa", lat: float = -12.5, lon: float = -76.9
) -> dict[str, Any]:
    return {"name": name, "lat": lat, "lon": lon}


@pytest.mark.parametrize(
    ("points", "error"),
    [
        pytest.param([_point(lat=-2.5)], "less than or equal", id="north of Peru"),
        pytest.param([_point(lon=-83)], "greater than or equal", id="too far west"),
        pytest.param([_point(lon=-69)], "less than or equal", id="inland"),
        pytest.param([_point(name="  ")], "at least 1 character", id="blank name"),
        pytest.param([_point(name="x" * 41)], "at most 40", id="long name"),
        pytest.param([_point(name="callao")], "already in use", id="a station"),
        pytest.param(
            [_point(name="Playa"), _point(name="PLAYA")],
            "already in use",
            id="repeated",
        ),
        pytest.param(
            [_point(name=f"P{i}") for i in range(6)], "at most 5", id="six points"
        ),
    ],
)
def test_a_point_is_refused(points: list[dict[str, Any]], error: str) -> None:
    with pytest.raises(ValidationError, match=error):
        _input(points)


def test_a_point_name_is_trimmed() -> None:
    assert _input([_point(name="  Playa  ")]).points[0].name == "Playa"
