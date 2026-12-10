"""Run the tsunami forecast on its own for every large offshore earthquake.

Every poll asks USGS for the earthquakes of at least MIN_MAGNITUDE in the last
REVISIT that it flags as oceanic and whose forecast domain the bathymetry
covers. Each one gets a forecast job through the compute API. The fault is the
plane of USGS's preferred moment tensor; until USGS publishes one the job takes
the mecfoc table's, and the event runs again once the tensor appears. So an
event runs at most twice.

A job's outputs expire with retention, so a completed forecast is copied to
`forecasts/{event}/`, and `forecasts/index.json` lists every forecast; the
compute API serves both. Nothing here touches the database.
"""

import logging
import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

import urllib3

from api.core.storage import OutputStore
from api.schemas import Fault, ForecastSummary
from api.usgs import Event, Usgs
from tsdhn.domain import EarthquakeInput, Mechanism
from tsdhn.engine import SPECS_BY_NAME
from tsdhn.forecast import reaches

__all__ = ["MIN_MAGNITUDE", "REVISIT", "Compute", "poll", "simulation_id"]

logger = logging.getLogger(__name__)

MIN_MAGNITUDE = 7.0
REVISIT = timedelta(days=3)
FINAL = frozenset({"completed", "failed"})

# Job ids are uuid5 names under this namespace, so a repeated poll asks for
# the same job and the compute API returns it instead of queueing another.
NAMESPACE = uuid.UUID("5d7c4b1e-2f0a-4c55-9a43-7c2b8e1f6a30")


class ComputeError(Exception):
    """The compute API refused a request."""


class Compute:
    """The compute API, as the web server calls it."""

    def __init__(self, http: urllib3.PoolManager, url: str, token: str) -> None:
        self._http = http
        self._url = url.rstrip("/")
        self._headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        }

    def submit(self, simulation_id: str, data: EarthquakeInput) -> str:
        """Queue a forecast job, or find the one queued before; return its status."""
        body = {
            "simulation_id": simulation_id,
            "input": data.model_dump(mode="json"),
            "model": "forecast",
        }
        answer = self._request("POST", "/jobs", body)
        status: str = answer["status"]
        return status

    def job(self, simulation_id: str) -> dict[str, Any]:
        return self._request("GET", f"/jobs/{simulation_id}")

    def outputs(self, simulation_id: str) -> dict[str, str]:
        """Return each output's name and stored file name."""
        answer = self._request("GET", f"/jobs/{simulation_id}/outputs")
        return {output["name"]: output["filename"] for output in answer["outputs"]}

    def _request(
        self, method: str, path: str, body: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        response = self._http.request(
            method, f"{self._url}{path}", json=body, headers=self._headers
        )
        if response.status >= 500:
            raise urllib3.exceptions.HTTPError(
                f"the compute API answered {response.status} to {method} {path}"
            )
        if response.status >= 400:
            raise ComputeError(
                f"the compute API answered {response.status} to {method} {path}: "
                f"{response.data.decode(errors='replace')}"
            )
        answer: dict[str, Any] = response.json()
        return answer


def simulation_id(event: str, fault: str) -> str:
    return str(uuid.uuid5(NAMESPACE, f"{event}/{fault}"))


def poll(
    usgs: Usgs,
    compute: Compute,
    store: OutputStore,
    now: datetime,
    stopping: Callable[[], bool] = lambda: False,
) -> int:
    """Queue the forecasts new events need, follow the open ones, and return
    how many index entries changed.

    The index is published after each change, so a restart loses nothing.
    """
    index = {forecast["event"]: forecast for forecast in store.forecasts()}
    changed = 0

    def publish(entry: dict[str, Any]) -> None:
        nonlocal changed
        index[entry["event"]] = entry
        store.publish_forecasts(_ordered(index))
        changed += 1

    for event in _forecastable(usgs.events(now - REVISIT, MIN_MAGNITUDE)):
        if stopping():
            return changed
        known = index.get(event.id)
        if known is not None and known["fault"] == "usgs":
            continue
        mechanism = usgs.mechanism(event.id)
        if known is not None and mechanism is None:
            continue
        publish(_queue(compute, event, mechanism))
        logger.info(
            "queued the forecast of %s (M%.1f) with the %s fault",
            event.id,
            event.magnitude,
            "USGS" if mechanism else "table",
        )

    for entry in list(index.values()):
        if stopping():
            return changed
        if entry["status"] in FINAL:
            continue
        followed = _follow(compute, store, entry)
        if followed != entry:
            publish(followed)
    return changed


def _forecastable(events: list[Event]) -> list[Event]:
    """Return the oceanic events the bathymetry covers, newest first."""
    return sorted(
        (e for e in events if e.oceanic and reaches(e.lon, e.lat)),
        key=lambda event: event.origin,
        reverse=True,
    )


def _queue(
    compute: Compute, event: Event, mechanism: Mechanism | None
) -> dict[str, Any]:
    fault: Fault = "table" if mechanism is None else "usgs"
    job = simulation_id(event.id, fault)
    data = EarthquakeInput(
        Mw=event.magnitude,
        h=event.depth,
        lat0=event.lat,
        lon0=event.lon,
        origin=event.origin,
        mechanism=mechanism,
    )
    error = None
    try:
        status = compute.submit(job, data)
    except ComputeError as refused:
        status, error = "failed", str(refused)
    return ForecastSummary(
        event=event.id,
        origin=_stamp(event.origin),
        lon=event.lon,
        lat=event.lat,
        depth=event.depth,
        magnitude=event.magnitude,
        magnitude_type=event.magnitude_type,
        place=event.place,
        fault=fault,
        mechanism=mechanism,
        simulation_id=job,
        status=status,
        error=error,
        updated_at=_stamp(datetime.now(UTC)),
    ).model_dump(mode="json")


def _follow(
    compute: Compute, store: OutputStore, entry: dict[str, Any]
) -> dict[str, Any]:
    """Return the entry with its job's progress, copying the files once done."""
    job = entry["simulation_id"]
    try:
        state = compute.job(job)
        files = compute.outputs(job) if state["status"] == "completed" else {}
    except ComputeError as error:
        return _updated(entry, status="failed", error=str(error))
    update: dict[str, Any] = {
        "status": state["status"],
        "calculation": state.get("calculation"),
        "travel_times": state.get("travel_times"),
        "error": state.get("error"),
    }
    if files:
        # The job row keeps the other outputs, and never expires.
        objects = {
            name: filename
            for name, filename in files.items()
            if SPECS_BY_NAME[name].storage == "object"
        }
        store.copy_forecast(entry["event"], job, objects)
        update["files"] = sorted(files)
    return _updated(entry, **update)


def _updated(entry: dict[str, Any], **update: Any) -> dict[str, Any]:
    if all(entry.get(key) == value for key, value in update.items()):
        return entry
    return {**entry, **update, "updated_at": _stamp(datetime.now(UTC))}


def _ordered(index: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(index.values(), key=lambda entry: entry["origin"], reverse=True)


def _stamp(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
