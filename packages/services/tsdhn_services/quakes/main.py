"""The quakes service: map recorded shaking and forecast large tsunamis.

Each poll runs `maps.poll`, which maps the shaking of the earthquakes IGP's
accelerometers record, then `forecasts.poll`, which queues the tsunami forecast
of large offshore or coastal earthquakes. The service has no database access:
it reads and writes through the site's service routes.

Run one instance per deployment, on one simulation host.
"""

import logging
import signal
import sys
import tempfile
import threading
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from types import FrameType

import urllib3

from tsdhn.forecast import BATHYMETRY
from tsdhn.runtime import resolve_model_dir
from tsdhn_services.quakes import forecasts, maps
from tsdhn_services.quakes.aceldat import Aceldat
from tsdhn_services.quakes.coast import Coast
from tsdhn_services.quakes.settings import (
    HEARTBEAT_FILE,
    LOG_LEVEL,
    POLL_SECONDS,
    SERVICE_TOKEN,
    SITE_URL,
)
from tsdhn_services.quakes.site import Site, SiteError
from tsdhn_services.quakes.usgs import Usgs

logger = logging.getLogger(__name__)

_UNANSWERED = (urllib3.exceptions.HTTPError, OSError)


def main() -> None:  # pragma: no cover
    logging.basicConfig(
        level=LOG_LEVEL,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )
    if not SITE_URL:
        raise SystemExit("TSDHN_SITE_URL is not set")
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
    site = Site(http, SITE_URL, SERVICE_TOKEN)
    model_dir, _ = resolve_model_dir()
    coast = Coast(model_dir / BATHYMETRY, forecasts.COAST)

    def map_events() -> int:
        with tempfile.TemporaryDirectory(prefix="aceldat-") as name:
            source = Aceldat(http, Path(name))
            return maps.poll(source, site, datetime.now(UTC), checkpoint)

    def forecast(now: datetime) -> int:
        return forecasts.poll(usgs, site, coast, now, checkpoint)

    if len(sys.argv) > 1:
        # `tsdhn-quakes REPLAY_AT` runs one forecast poll as at that ISO
        # instant and exits, to replay a past earthquake.
        forecast(datetime.fromisoformat(sys.argv[1]))
        return
    logger.info(
        "mapping ACELDAT events and forecasting large offshore ones every %d s",
        POLL_SECONDS,
    )
    while not stop.is_set():
        _attempt("ACELDAT", map_events)
        if not stop.is_set():
            _attempt("USGS", lambda: forecast(datetime.now(UTC)))
        _beat()
        stop.wait(POLL_SECONDS)


def _beat() -> None:  # pragma: no cover
    if HEARTBEAT_FILE is not None:
        HEARTBEAT_FILE.touch()


def _attempt(source: str, run: Callable[[], int]) -> None:  # pragma: no cover
    """Run one poll; a failure waits for the next one instead of stopping."""
    try:
        run()
    except _UNANSWERED as error:
        logger.warning("%s or the site did not answer: %s", source, error)
    except SiteError as error:
        logger.warning("%s", error)


if __name__ == "__main__":  # pragma: no cover
    main()
