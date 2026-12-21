"""The quakes service's settings, read from the environment once at start."""

import os
from pathlib import Path

__all__ = [
    "HEARTBEAT_FILE",
    "LOG_LEVEL",
    "POLL_SECONDS",
    "SERVICE_TOKEN",
    "SITE_URL",
]

LOG_LEVEL = os.environ.get("TSDHN_LOG_LEVEL", "INFO").upper()

POLL_SECONDS = int(os.environ.get("TSDHN_QUAKE_POLL_SECONDS", "300"))
# The service touches this file between events and polls. When unset, it does
# not write a heartbeat file.
HEARTBEAT_FILE: Path | None = (
    Path(os.environ["TSDHN_QUAKE_HEARTBEAT_FILE"])
    if os.environ.get("TSDHN_QUAKE_HEARTBEAT_FILE")
    else None
)
# The site the service publishes its maps to and queues forecasts on.
SITE_URL = os.environ.get("TSDHN_SITE_URL", "")
SERVICE_TOKEN = os.environ.get("COMPUTE_API_TOKEN", "")
