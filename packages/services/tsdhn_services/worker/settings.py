import os
from pathlib import Path
from typing import cast, get_args

from tsdhn.domain import JobKind

__all__ = [
    "ENROLLMENT_CODE",
    "EXIT_ON_UPDATE",
    "JOBS_DIR",
    "LOG_LEVEL",
    "NUMBA_THREADS",
    "REVISION",
    "WORKER_API_URL",
    "WORKER_CONCURRENCY",
    "WORKER_CREDENTIAL_FILE",
    "WORKER_HEARTBEAT_FILE",
    "WORKER_KINDS",
    "WORKER_NAME",
]

JOBS_DIR: Path = Path(os.environ.get("TSDHN_JOBS_DIR", "jobs")).resolve()

LOG_LEVEL = os.environ.get("TSDHN_LOG_LEVEL", "INFO").upper()

# One simulation saturates the machine's cores, so the worker runs one job at a
# time unless a deployment says otherwise.
WORKER_CONCURRENCY = int(os.environ.get("TSDHN_WORKER_CONCURRENCY", "1"))


# The kinds of job the worker claims, comma-separated. A flood job takes over an
# hour, so a host runs floods in a second process that takes only `flood`, and
# a wave job never waits behind one.
def _kinds(value: str) -> tuple[JobKind, ...]:
    kinds = tuple(dict.fromkeys(kind.strip() for kind in value.split(",")))
    if not kinds or any(kind not in get_args(JobKind) for kind in kinds):
        raise SystemExit(
            f"error: TSDHN_WORKER_KINDS is {value!r}; use wave, flood or wave,flood"
        )
    return cast(tuple[JobKind, ...], kinds)


WORKER_KINDS = _kinds(os.environ.get("TSDHN_WORKER_KINDS") or "wave")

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

# Set where a supervisor pulls the image and starts the worker again after it
# exits (apps/web/src/lib/machine-setup.ts). The worker then finishes its jobs and
# exits when the site has a newer release.
EXIT_ON_UPDATE = os.environ.get("TSDHN_WORKER_EXIT_ON_UPDATE") == "1"

# Unset means Numba uses the CPUs visible to the process.
NUMBA_THREADS: int | None = (
    int(os.environ["TSDHN_NUMBA_THREADS"])
    if os.environ.get("TSDHN_NUMBA_THREADS")
    else None
)
