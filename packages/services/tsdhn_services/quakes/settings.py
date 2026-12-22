"""The quakes service's settings, read from the environment once at start."""

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

__all__ = ["QuakesSettings"]


@dataclass(frozen=True, slots=True)
class QuakesSettings:
    # The site the service publishes its maps to and queues forecasts on.
    site_url: str
    service_token: str
    # The commit the image was built from; empty in a checkout.
    revision: str
    log_level: str
    poll_seconds: int
    # The service touches this file between events and polls.
    heartbeat_file: Path | None

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> QuakesSettings:
        """Read every setting; raise `SystemExit` naming the first bad one."""
        site_url = env.get("TSDHN_SITE_URL", "")
        if not site_url:
            raise SystemExit("error: TSDHN_SITE_URL is not set")
        poll = env.get("TSDHN_QUAKE_POLL_SECONDS") or "300"
        if not poll.isdigit() or int(poll) < 1:
            raise SystemExit(
                f"error: TSDHN_QUAKE_POLL_SECONDS is {poll!r}; "
                "use a whole number of seconds"
            )
        heartbeat = env.get("TSDHN_QUAKE_HEARTBEAT_FILE")
        return cls(
            site_url=site_url,
            service_token=env.get("COMPUTE_API_TOKEN", ""),
            revision=env.get("TSDHN_REVISION", ""),
            log_level=env.get("TSDHN_LOG_LEVEL", "INFO").upper(),
            poll_seconds=int(poll),
            heartbeat_file=Path(heartbeat) if heartbeat else None,
        )
