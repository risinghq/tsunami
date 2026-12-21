"""ACELDAT, IGP's accelerometer service: its events, stations and records."""

import logging
from collections.abc import Callable
from pathlib import Path

import urllib3

from tsunami.strongmotion import (
    EVENTS,
    STATIONS,
    Event,
    Record,
    Station,
    events_query,
    read_events,
    read_record,
    read_stations,
    record_url,
    stations_query,
)

__all__ = ["Aceldat"]

logger = logging.getLogger(__name__)


class Aceldat:
    """ACELDAT's answers, each saved under folder while its parser reads it."""

    def __init__(self, http: urllib3.PoolManager, folder: Path) -> None:
        self._http = http
        self._folder = folder

    def events(self, year: int) -> list[Event]:
        response = self._post(EVENTS, events_query(year))
        return self._read(response, f"{year}.json", read_events)

    def stations(self, event: Event) -> list[Station]:
        response = self._post(STATIONS, stations_query(event))
        return self._read(response, f"{event.number}.json", read_stations)

    def record(self, event: Event, station: Station) -> Record | None:
        """Return a station's record, or None when IGP has no usable file."""
        url = record_url(event, station)
        response = self._http.request("GET", url)
        if response.status == 404:
            return None
        name = url.rsplit("/", 1)[-1]
        try:
            return self._read(response, name, read_record)
        except ValueError as error:
            logger.warning("skipping %s: %s", name, error)
            return None

    def _post(self, url: str, body: bytes) -> urllib3.BaseHTTPResponse:
        return self._http.request(
            "POST", url, body=body, headers={"Content-Type": "application/json"}
        )

    def _read[T](
        self, response: urllib3.BaseHTTPResponse, name: str, parse: Callable[[Path], T]
    ) -> T:
        if response.status != 200:
            raise urllib3.exceptions.HTTPError(
                f"ACELDAT answered {response.status} for {name}"
            )
        path = self._folder / name
        path.write_bytes(response.data)
        try:
            return parse(path)
        finally:
            path.unlink()
