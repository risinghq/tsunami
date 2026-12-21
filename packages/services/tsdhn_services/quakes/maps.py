"""Map the shaking of every earthquake IGP's accelerometers record.

Every poll asks ACELDAT for the events of the year and maps each event the
site does not list yet. IGP adds an event's records over the following hours,
so an event younger than REVISIT is mapped again whenever IGP lists a
different number of stations for it. Each map goes to the site: its grids
first, then its summary, grid headers and station files.
"""

import json
import logging
import tempfile
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np

from tsdhn_services.quakes.aceldat import Aceldat
from tsdhn_services.quakes.schemas import QuakeSummary
from tsdhn_services.quakes.site import Site
from tsunami.strongmotion import (
    LARGER,
    Event,
    Record,
    intensity,
    observe,
    regime,
    shakemap,
    write,
)

__all__ = ["PERIODS", "REVISIT", "map_quake", "poll"]

logger = logging.getLogger(__name__)

# PGA, then the periods in seconds ShakeMap publishes PSA at.
PERIODS = (0.0, 0.3, 1.0, 3.0)
REVISIT = timedelta(days=3)


def map_quake(
    event: Event, records: list[Record], listed: int, folder: Path
) -> QuakeSummary:
    """Write an event's maps into folder and summarise them."""
    kind = regime(event.lon, event.lat, event.depth)
    largest_intensity = None
    largest_pga = None
    for period in PERIODS:
        observations = [observe(record, period) for record in records]
        shaking = shakemap(event, kind, observations, period)
        write(shaking, folder)
        if period == 0.0:
            largest_intensity = float(intensity(LARGER * np.exp(shaking.median)).max())
            largest_pga = max((o.value for o in observations), default=None)
    return _summary(event, listed, len(records)).model_copy(
        update={
            "regime": kind,
            "largest_intensity": largest_intensity,
            "largest_pga": largest_pga,
            "files": sorted(path.name for path in folder.iterdir()),
        }
    )


def poll(
    source: Aceldat,
    site: Site,
    now: datetime,
    stopping: Callable[[], bool] = lambda: False,
) -> int:
    """Map the events that are new or gained stations, and return how many.

    Events go newest first, and each map is stored as soon as it is made, so a
    restart keeps every map already made.
    """
    index = {quake["number"]: quake for quake in site.quakes()}
    years = sorted({now.year, (now - REVISIT).year})
    catalogue = [event for year in years for event in source.events(year)]
    mapped = 0
    for event in sorted(catalogue, key=lambda event: event.origin, reverse=True):
        if stopping():
            break
        known = index.get(event.number)
        if known is not None and not _recent(event, now):
            continue
        stations = source.stations(event)
        if known is not None and known.get("stations") == len(stations):
            continue
        records = [
            record
            for station in stations
            if (record := source.record(event, station)) is not None
        ]
        with tempfile.TemporaryDirectory(prefix=f"quake-{event.number}-") as name:
            folder = Path(name)
            summary = _map_or_fail(event, records, len(stations), folder)
            _publish(site, summary, folder)
        mapped += 1
        logger.info(
            "mapped event %d (M%.1f) from %d records",
            event.number,
            event.magnitude,
            len(records),
        )
    return mapped


def _publish(site: Site, summary: QuakeSummary, folder: Path) -> None:
    """Upload the grids, then store the summary that names them.

    The summary goes last, so the site never lists a grid that is not there yet.
    """
    paths = sorted(folder.iterdir())
    for path in paths:
        if path.suffix == ".u16":
            site.put_grid(summary.number, path)
    documents: dict[str, Any] = {
        path.name: json.loads(path.read_text())
        for path in paths
        if path.suffix != ".u16"
    }
    site.put_quake({**summary.model_dump(mode="json"), "documents": documents})


def _map_or_fail(
    event: Event, records: list[Record], listed: int, folder: Path
) -> QuakeSummary:
    """Map the event; a map that cannot be made is listed with its reason."""
    try:
        return map_quake(event, records, listed, folder)
    except Exception as error:
        logger.exception("cannot map event %d", event.number)
        for path in folder.iterdir():
            path.unlink()
        reason = str(error) or type(error).__name__
        return _summary(event, listed, len(records)).model_copy(
            update={"error": reason}
        )


def _summary(event: Event, listed: int, records: int) -> QuakeSummary:
    """Return the summary of an event with no map yet."""
    return QuakeSummary(
        number=event.number,
        origin=_origin(event).strftime("%Y-%m-%dT%H:%M:%SZ"),
        lon=event.lon,
        lat=event.lat,
        depth=event.depth,
        magnitude=event.magnitude,
        stations=listed,
        records=records,
        mapped_at=_now(),
    )


def _origin(event: Event) -> datetime:
    return datetime.fromisoformat(str(event.origin.astype("datetime64[s]"))).replace(
        tzinfo=UTC
    )


def _recent(event: Event, now: datetime) -> bool:
    return now - _origin(event) < REVISIT


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")
