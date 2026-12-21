"""The inputs the web's earthquakeInputSchema must judge as EarthquakeInput does.

apps/web/src/lib/schema/earthquake.test.ts reads the same cases, so the site
refuses an event when it is queued rather than when a worker claims it.
"""

import json
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from tsdhn.domain import EarthquakeInput

CASES = json.loads(
    (Path(__file__).parent / "data" / "earthquake-inputs.json").read_text(
        encoding="utf-8"
    )
)


@pytest.mark.parametrize("case", CASES, ids=[case["name"] for case in CASES])
def test_earthquake_input_verdict(case: dict[str, Any]) -> None:
    try:
        EarthquakeInput.model_validate(case["input"])
    except ValidationError:
        accepted = False
    else:
        accepted = True
    assert accepted is case["valid"]
