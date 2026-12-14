"""The reference estimates that the web app's own calculator is also tested against.

Run this file as a script to write them again after a change to the calculator.
"""

import json
from pathlib import Path
from typing import Any

import pytest

from tsdhn.calculator import TsunamiCalculator
from tsdhn.domain import EarthquakeInput

REFERENCE = Path(__file__).parent / "data" / "estimates.json"
MODEL_DIR = Path(__file__).resolve().parents[3] / "model"

CASES = json.loads(REFERENCE.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def calculator() -> TsunamiCalculator:
    return TsunamiCalculator(MODEL_DIR)


def estimate(calculator: TsunamiCalculator, source: dict[str, Any]) -> dict[str, Any]:
    earthquake = EarthquakeInput.model_validate(source)
    calculation = calculator.calculate_earthquake_parameters(earthquake)
    travel_times = calculator.calculate_tsunami_travel_times(earthquake)
    return {
        "calculation": calculation.model_dump(mode="json"),
        "travel_times": travel_times.model_dump(mode="json"),
    }


def close_to(value: Any) -> Any:
    """Equal to `value`, with its numbers compared to nine significant digits."""
    if isinstance(value, dict):
        return {key: close_to(item) for key, item in value.items()}
    if isinstance(value, list):
        return [close_to(item) for item in value]
    if isinstance(value, float):
        return pytest.approx(value, rel=1e-9)
    return value


@pytest.mark.parametrize("case", CASES, ids=[case["name"] for case in CASES])
def test_calculator_gives_the_reference_estimate(
    calculator: TsunamiCalculator, case: dict[str, Any]
) -> None:
    assert estimate(calculator, case["input"]) == close_to(case["estimate"])


if __name__ == "__main__":
    fresh = TsunamiCalculator(MODEL_DIR)
    written = [{**case, "estimate": estimate(fresh, case["input"])} for case in CASES]
    REFERENCE.write_text(
        json.dumps(written, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
