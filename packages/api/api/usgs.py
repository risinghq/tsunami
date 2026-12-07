"""Read large earthquakes and their moment tensors from the USGS event service.

The service is FDSN's event web service with GeoJSON answers:
https://earthquake.usgs.gov/fdsnws/event/1/. An event's `tsunami` flag is 1
when it is large and in an oceanic region, which is the test for "offshore".
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlencode

import urllib3

from tsdhn.domain import Mechanism

__all__ = ["QUERY", "Event", "Usgs", "parse_events", "preferred_mechanism"]

QUERY = "https://earthquake.usgs.gov/fdsnws/event/1/query"


@dataclass(frozen=True)
class Event:
    """An earthquake as the USGS feed lists it. Depth is in kilometres."""

    id: str
    origin: datetime
    lon: float
    lat: float
    depth: float
    magnitude: float
    magnitude_type: str
    place: str
    oceanic: bool


class Usgs:
    """The USGS event service."""

    def __init__(self, http: urllib3.PoolManager) -> None:
        self._http = http

    def events(self, since: datetime, min_magnitude: float) -> list[Event]:
        """Return the events since `since` of at least `min_magnitude`."""
        return parse_events(
            self._get(
                {
                    "format": "geojson",
                    "starttime": since.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S"),
                    "minmagnitude": min_magnitude,
                    "orderby": "time",
                }
            )
        )

    def mechanism(self, event_id: str) -> Mechanism | None:
        """Return the event's preferred moment tensor plane, if USGS has one."""
        return preferred_mechanism(
            self._get({"format": "geojson", "eventid": event_id})
        )

    def _get(self, query: dict[str, Any]) -> dict[str, Any]:
        response = self._http.request("GET", f"{QUERY}?{urlencode(query)}")
        if response.status != 200:
            raise urllib3.exceptions.HTTPError(f"USGS answered {response.status}")
        document: dict[str, Any] = response.json()
        return document


def parse_events(feed: dict[str, Any]) -> list[Event]:
    """Read the events of a GeoJSON feed."""
    events = []
    for feature in feed["features"]:
        properties = feature["properties"]
        lon, lat, depth = feature["geometry"]["coordinates"][:3]
        events.append(
            Event(
                id=feature["id"],
                origin=datetime.fromtimestamp(properties["time"] / 1000, UTC),
                lon=float(lon),
                lat=float(lat),
                depth=float(depth),
                magnitude=float(properties["mag"]),
                magnitude_type=properties.get("magType") or "",
                place=properties.get("place") or "",
                oceanic=properties.get("tsunami") == 1,
            )
        )
    return events


def preferred_mechanism(detail: dict[str, Any]) -> Mechanism | None:
    """Return a plane of the event's preferred moment tensor.

    USGS ranks its moment tensors by `preferredWeight`. A moment tensor gives
    two nodal planes and cannot say which one slipped; the shallower dip is
    the subduction interface for the thrusts that make large tsunamis.
    """
    tensors = detail["properties"].get("products", {}).get("moment-tensor", [])
    if not tensors:
        return None
    best = max(tensors, key=lambda product: product.get("preferredWeight", 0))
    properties = best["properties"]
    try:
        planes = [
            Mechanism(
                strike=float(properties[f"nodal-plane-{n}-strike"]),
                dip=float(properties[f"nodal-plane-{n}-dip"]),
                rake=float(properties[f"nodal-plane-{n}-rake"]),
            )
            for n in (1, 2)
        ]
    except KeyError, ValueError:
        return None
    return min(planes, key=lambda plane: plane.dip)
