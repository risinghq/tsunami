import os
from pathlib import Path
from typing import Literal, cast, get_args

__all__ = [
    "COMPUTE_TOKEN",
    "COMPUTE_URL",
    "ENROLLMENT_CODE",
    "JOBS_DIR",
    "LOG_LEVEL",
    "NUMBA_THREADS",
    "QUAKE_HEARTBEAT_FILE",
    "QUAKE_POLL_SECONDS",
    "REVISION",
    "SITE_URL",
    "WORKER_API_URL",
    "WORKER_CONCURRENCY",
    "WORKER_CREDENTIAL_FILE",
    "WORKER_FLOODS",
    "WORKER_HEARTBEAT_FILE",
    "WORKER_NAME",
    "Floods",
]

JOBS_DIR: Path = Path(os.environ.get("TSDHN_JOBS_DIR", "jobs")).resolve()

LOG_LEVEL = os.environ.get("TSDHN_LOG_LEVEL", "INFO").upper()

# One simulation saturates the machine's cores, so the worker runs one job at a
# time unless a deployment says otherwise.
WORKER_CONCURRENCY = int(os.environ.get("TSDHN_WORKER_CONCURRENCY", "1"))

# Whether the worker claims runs that flood a coast. One takes over an hour, so
# a host runs them in a second process that takes `only` them, and a forecast
# never waits behind one.
Floods = Literal["none", "also", "only"]


def _floods(value: str) -> Floods:
    if value not in get_args(Floods):
        raise SystemExit(
            f"error: TSDHN_WORKER_FLOODS is {value!r}; use none, also or only"
        )
    return cast(Floods, value)


WORKER_FLOODS = _floods(os.environ.get("TSDHN_WORKER_FLOODS") or "none")

# The worker touches this file while the site's worker routes answer. When
# unset, the worker does not write a heartbeat file.
WORKER_HEARTBEAT_FILE: Path | None = (
    Path(os.environ["TSDHN_WORKER_HEARTBEAT_FILE"])
    if os.environ.get("TSDHN_WORKER_HEARTBEAT_FILE")
    else None
)

# The base of the site's worker routes, `https://SITE/api/worker`. The worker
# holds no database or storage credential: it uploads to presigned URLs.
WORKER_API_URL = os.environ.get("TSDHN_WORKER_API_URL", "").rstrip("/")
# Spent on the first start. The credential it buys is kept in
# WORKER_CREDENTIAL_FILE, so later starts ignore it.
ENROLLMENT_CODE = os.environ.get("TSDHN_ENROLLMENT_CODE", "")
WORKER_NAME = os.environ.get("TSDHN_WORKER_NAME", "")
# The commit the image was built from; the release build sets it. The site
# refuses claims from a commit its release workflow did not register.
REVISION: str | None = os.environ.get("TSDHN_REVISION") or None
WORKER_CREDENTIAL_FILE = Path(
    os.environ.get(
        "TSDHN_WORKER_CREDENTIAL_FILE", "/var/lib/tsdhn/worker-credential.json"
    )
)

QUAKE_POLL_SECONDS = int(os.environ.get("TSDHN_QUAKE_POLL_SECONDS", "300"))
QUAKE_HEARTBEAT_FILE: Path | None = (
    Path(os.environ["TSDHN_QUAKE_HEARTBEAT_FILE"])
    if os.environ.get("TSDHN_QUAKE_HEARTBEAT_FILE")
    else None
)
# The quakes service publishes its maps to the site and queues forecasts
# through the site's compute routes.
SITE_URL = os.environ.get("TSDHN_SITE_URL", "")
COMPUTE_URL = os.environ.get("TSDHN_COMPUTE_URL", "")
COMPUTE_TOKEN = os.environ.get("COMPUTE_API_TOKEN", "")

# Unset means Numba uses the CPUs visible to the process.
NUMBA_THREADS: int | None = (
    int(os.environ["TSDHN_NUMBA_THREADS"])
    if os.environ.get("TSDHN_NUMBA_THREADS")
    else None
)
