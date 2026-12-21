"""The worker's settings, read from the environment once at start."""

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import cast, get_args

from tsdhn.domain import JobKind

__all__ = ["ConfigurationError", "WorkerSettings"]


class ConfigurationError(Exception):
    """The environment cannot start the process."""


@dataclass(frozen=True, slots=True)
class WorkerSettings:
    # The base of the site's worker routes, `https://SITE/api/worker`. The
    # worker holds no database or storage credential: it uploads to presigned
    # URLs.
    api_url: str
    jobs_dir: Path
    log_level: str
    # One simulation saturates the machine's cores, so the worker runs one job
    # at a time unless a deployment says otherwise.
    concurrency: int
    # A flood job takes over an hour, so a host runs floods in a second process
    # that takes only `flood`, and a wave job never waits behind one.
    kinds: tuple[JobKind, ...]
    # The worker touches this file while the site's worker routes answer.
    heartbeat_file: Path | None
    # Spent on the first start. The credential it buys is kept in
    # `credential_file`, so later starts ignore it.
    enrollment_code: str
    name: str
    credential_file: Path
    # The commit the image was built from; the release build sets it. The site
    # refuses claims from a commit its release workflow did not register.
    revision: str | None
    # Set where a supervisor pulls the image and starts the worker again after
    # it exits (apps/web/src/lib/machine-setup.ts). The worker then finishes its
    # jobs and exits when the site has a newer release.
    exit_on_update: bool
    # None means Numba uses the CPUs visible to the process.
    numba_threads: int | None

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> WorkerSettings:
        """Read every setting, raising one `ConfigurationError` that names each bad one."""
        errors: list[str] = []

        def integer(key: str, default: str, *, minimum: int) -> int:
            value = env.get(key) or default
            try:
                number = int(value)
            except ValueError:
                number = minimum - 1
            if number < minimum:
                errors.append(f"{key} is {value!r}; use a whole number from {minimum}")
            return number

        api_url = env.get("TSDHN_WORKER_API_URL", "").rstrip("/")
        if not api_url:
            errors.append(
                "TSDHN_WORKER_API_URL is empty; set it to the base URL of the "
                "site's worker routes"
            )
        raw_kinds = env.get("TSDHN_WORKER_KINDS") or "wave"
        kinds = tuple(dict.fromkeys(kind.strip() for kind in raw_kinds.split(",")))
        if any(kind not in get_args(JobKind) for kind in kinds):
            # Read as the default, a typo would leave every flood in the queue
            # unclaimed.
            errors.append(
                f"TSDHN_WORKER_KINDS is {raw_kinds!r}; use wave, flood or wave,flood"
            )
        concurrency = integer("TSDHN_WORKER_CONCURRENCY", "1", minimum=1)
        numba_threads = (
            integer("TSDHN_NUMBA_THREADS", "", minimum=1)
            if env.get("TSDHN_NUMBA_THREADS")
            else None
        )
        if errors:
            raise ConfigurationError("\n".join(errors))

        heartbeat = env.get("TSDHN_WORKER_HEARTBEAT_FILE")
        return cls(
            api_url=api_url,
            jobs_dir=Path(env.get("TSDHN_JOBS_DIR", "jobs")).resolve(),
            log_level=env.get("TSDHN_LOG_LEVEL", "INFO").upper(),
            concurrency=concurrency,
            kinds=cast(tuple[JobKind, ...], kinds),
            heartbeat_file=Path(heartbeat) if heartbeat else None,
            enrollment_code=env.get("TSDHN_ENROLLMENT_CODE", ""),
            name=env.get("TSDHN_WORKER_NAME", ""),
            credential_file=Path(
                env.get(
                    "TSDHN_WORKER_CREDENTIAL_FILE",
                    "/var/lib/tsdhn/worker-credential.json",
                )
            ),
            revision=env.get("TSDHN_REVISION") or None,
            exit_on_update=env.get("TSDHN_WORKER_EXIT_ON_UPDATE") == "1",
            numba_threads=numba_threads,
        )
