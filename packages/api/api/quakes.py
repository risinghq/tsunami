"""Map the shaking of every earthquake IGP's accelerometers record.

Every poll asks ACELDAT for the events of the year. The service maps each
event the quake index does not list yet. IGP adds an event's records over the
following hours, so an event younger than REVISIT is mapped again whenever IGP
lists a different number of stations for it. Each map goes to object storage
under `quakes/{number}/`, and `quakes/index.json` lists every map; the compute
API serves both. Nothing here touches the database.

When `TSDHN_FORECAST_COMPUTE_URL` is set, each poll also runs
`api.forecasts.poll`, which queues the tsunami forecast of large offshore
earthquakes.

Run one instance per deployment, on the main host.
"""

import logging
import signal
import tempfile
import threading
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import FrameType

import numpy as np
import urllib3

from api import forecasts
from api.core.errors import TransientInfraError
from api.core.settings import (
    FORECAST_COMPUTE_TOKEN,
    FORECAST_COMPUTE_URL,
    LOG_LEVEL,
    QUAKE_HEARTBEAT_FILE,
    QUAKE_POLL_SECONDS,
)
from api.core.storage import OutputStore, output_store
from api.schemas import QuakeSummary
from api.usgs import Usgs
from tsunami.strongmotion import (
    EVENTS,
    LARGER,
    STATIONS,
    Event,
    Record,
    Station,
    events_query,
    intensity,
    observe,
    read_events,
    read_record,
    read_stations,
    record_url,
    regime,
    shakemap,
    stations_query,
    write,
)

logger = logging.getLogger(__name__)

# PGA, then the periods in seconds ShakeMap publishes PSA at.
PERIODS = (0.0, 0.3, 1.0, 3.0)
REVISIT = timedelta(days=3)

_UNANSWERED = (urllib3.exceptions.HTTPError, OSError)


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
    store: OutputStore,
    now: datetime,
    stopping: Callable[[], bool] = lambda: False,
) -> int:
    """Map the events that are new or gained stations, and return how many.

    Events go newest first, and the index is published after each, so a
    restart keeps every map already made.
    """
    index = {quake["number"]: quake for quake in store.quakes()}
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
            index[event.number] = summary.model_dump()
            store.publish_quake(event.number, folder, _ordered(index))
        mapped += 1
        logger.info(
            "mapped event %d (M%.1f) from %d records",
            event.number,
            event.magnitude,
            len(records),
        )
    return mapped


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


def _ordered(index: dict[int, dict[str, object]]) -> list[dict[str, object]]:
    return sorted(index.values(), key=lambda quake: str(quake["origin"]), reverse=True)


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _beat() -> None:
    if QUAKE_HEARTBEAT_FILE is not None:
        QUAKE_HEARTBEAT_FILE.touch()


def main() -> None:  # pragma: no cover
    logging.basicConfig(
        level=LOG_LEVEL,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )
    stop = threading.Event()

    def on_signal(_signum: int, _frame: FrameType | None) -> None:
        stop.set()

    for received in (signal.SIGTERM, signal.SIGINT):
        signal.signal(received, on_signal)

    def checkpoint() -> bool:
        """Mark the service alive between events and report a stop request."""
        _beat()
        return stop.is_set()

    http = urllib3.PoolManager(
        timeout=urllib3.Timeout(connect=10.0, read=60.0),
        retries=urllib3.Retry(total=3, backoff_factor=2.0),
        headers={"User-Agent": "tsunami-quakes"},
    )
    usgs = Usgs(http)
    compute = (
        forecasts.Compute(http, FORECAST_COMPUTE_URL, FORECAST_COMPUTE_TOKEN)
        if FORECAST_COMPUTE_URL
        else None
    )
    logger.info(
        "mapping ACELDAT events every %d s, %s",
        QUAKE_POLL_SECONDS,
        "forecasting large offshore ones" if compute else "forecasting none",
    )
    while not stop.is_set():
        with tempfile.TemporaryDirectory(prefix="aceldat-") as name:
            try:
                poll(
                    Aceldat(http, Path(name)),
                    output_store,
                    datetime.now(UTC),
                    checkpoint,
                )
            except _UNANSWERED as error:
                logger.warning("ACELDAT did not answer: %s", error)
            except TransientInfraError as error:
                logger.warning("%s", error)
        if compute is not None and not stop.is_set():
            try:
                forecasts.poll(
                    usgs, compute, output_store, datetime.now(UTC), checkpoint
                )
            except _UNANSWERED as error:
                logger.warning("USGS or the compute API did not answer: %s", error)
            except TransientInfraError as error:
                logger.warning("%s", error)
        _beat()
        stop.wait(QUAKE_POLL_SECONDS)


if __name__ == "__main__":  # pragma: no cover
    main()
