"""Read instrumental readings from the NCEI Global Historical Tsunami Database.

The HazEL service (https://www.ngdc.noaa.gov/hazel) lists for each event its
run-up and gauge readings, with no key. A tide-gauge or DART reading gives the
first arrival to the minute, the largest height and the dominant period.
"""

import json
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from enum import IntEnum
from pathlib import Path
from typing import Any

import numpy as np

SERVICE = "https://www.ngdc.noaa.gov/hazel/hazard-service/api/v1/tsunamis"


class Kind(IntEnum):
    """The database's typeMeasurementId for instrumental readings."""

    TIDE_GAUGE = 2
    DART = 3


# The typeMeasurementId of the post-tsunami survey's water and run-up heights,
# from the service's descriptors/tsunami/runup/measurement-types.
SURVEY = (4, 5)


@dataclass(frozen=True)
class Mark:
    """One post-tsunami survey height in metres above the sea at the time."""

    name: str
    lon: float
    lat: float
    height: float


@dataclass(frozen=True)
class Reading:
    """One gauge's reading of an event, NaT or NaN where the database has none."""

    name: str
    lon: float
    lat: float
    kind: Kind
    arrival: np.datetime64
    height: float
    period: float
    first_motion: str


def runups_url(event_id: int) -> str:
    """Return the address of an event's run-up and gauge readings."""
    return f"{SERVICE}/runups?tsunamiEventId={event_id}"


def events_url(min_year: int, max_year: int, country: str) -> str:
    """Return the address of the events from min_year to max_year in a country."""
    return f"{SERVICE}/events?minYear={min_year}&maxYear={max_year}&country={country}"


def read_readings(path: Path) -> list[Reading]:
    """Read the tide-gauge and DART readings from a runups response.

    Height is in metres and period in seconds. The database gives the
    arrival as day, hour and minute only, so the year and month come from
    the event, and a day before the event's falls in the next month.
    """
    items = json.loads(path.read_text())["items"]
    kinds = {k.value for k in Kind}
    return [_reading(item) for item in items if item.get("typeMeasurementId") in kinds]


def read_survey(path: Path) -> list[Mark]:
    """Read the survey's water and run-up heights from a runups response."""
    items = json.loads(path.read_text())["items"]
    return [
        Mark(
            name=item["locationName"],
            lon=float(item["longitude"]),
            lat=float(item["latitude"]),
            height=float(item["runupHt"]),
        )
        for item in items
        if item.get("typeMeasurementId") in SURVEY
        and item.get("runupHt") is not None
        and item.get("longitude") is not None
    ]


def _reading(item: dict[str, Any]) -> Reading:
    period = item.get("period")
    return Reading(
        name=item["locationName"],
        lon=float(item["longitude"]),
        lat=float(item["latitude"]),
        kind=Kind(item["typeMeasurementId"]),
        arrival=_arrival(item),
        height=float(item["runupHt"]) if item.get("runupHt") is not None else np.nan,
        period=60.0 * period if period is not None else np.nan,
        first_motion=item.get("firstMotion") or "",
    )


def _arrival(item: dict[str, Any]) -> np.datetime64:
    day, hour, minute = item.get("arrDay"), item.get("arrHour"), item.get("arrMin")
    if day is None or hour is None or minute is None:
        return np.datetime64("NaT", "s")
    month = date(item["year"], item["month"], 1)
    if day < item["day"]:
        month = (month + timedelta(days=31)).replace(day=1)
    return np.datetime64(datetime(month.year, month.month, day, hour, minute), "s")
