"""Run the tsunami forecast on its own for every large offshore or coastal
earthquake.

Every poll takes the earthquakes of the last REVISIT that USGS or IGP lists,
and keeps those of at least MIN_MAGNITUDE, at most MAX_DEPTH kilometres deep,
whose forecast domain the bathymetry covers. An earthquake both list is
USGS's. Each new one within COAST kilometres of the sea gets a forecast job
through the site, and its summary records why. The fault is the plane
of USGS's preferred moment tensor; until USGS publishes one the job takes the
mecfoc table's, and the event runs again once the tensor appears. A failed
forecast runs again on the next release, which may have fixed the cause. So an
event runs at most twice per release.

Each change of a forecast's summary goes to the site. The site keeps it, and
when the summary first reports the job completed it copies the job's large
files to `forecasts/{event}/`, where they outlive the job's retention.
"""

import logging
import uuid
from collections.abc import Callable, Iterable
from datetime import UTC, datetime, timedelta
from typing import Any

from tsdhn.domain import EarthquakeInput, Mechanism
from tsdhn.forecast import reaches
from tsdhn_services.quakes.coast import kilometres
from tsdhn_services.quakes.schemas import Fault, ForecastSummary, Source, Trigger
from tsdhn_services.quakes.site import Site, SiteError
from tsdhn_services.quakes.usgs import Event, Usgs

__all__ = [
    "COAST",
    "MAX_DEPTH",
    "MIN_MAGNITUDE",
    "REVISIT",
    "poll",
    "simulation_id",
]

logger = logging.getLogger(__name__)

MIN_MAGNITUDE = 6.5
MAX_DEPTH = 100.0
# About the rupture length of an M7, so an epicentre this close to the sea can
# rupture under it.
COAST = 50.0
REVISIT = timedelta(days=3)
FINAL = frozenset({"completed", "failed"})

# Two listings are one earthquake when their origins and epicentres are this
# close: the web's join of quakes and forecasts uses the same rule.
SAME_SECONDS = 90.0
SAME_KM = 150.0

# Job ids are uuid5 names under this namespace, so a repeated poll asks for
# the same job and the site returns it instead of queueing another.
NAMESPACE = uuid.UUID("5d7c4b1e-2f0a-4c55-9a43-7c2b8e1f6a30")

type Coast = Callable[[float, float], float | None]


def simulation_id(event: str, fault: str, revision: str) -> str:
    return str(uuid.uuid5(NAMESPACE, f"{event}/{fault}/{revision}"))


def poll(
    usgs: Usgs,
    site: Site,
    coast: Coast,
    now: datetime,
    revision: str,
    stopping: Callable[[], bool] = lambda: False,
) -> int:
    """Queue the forecasts new events need, follow the open ones, and return
    how many forecasts changed.

    `coast` gives an epicentre's distance to the sea in kilometres, or None
    when the sea is further than COAST. `revision` is the commit the service
    runs. Each change is stored as it happens, so a restart loses nothing.
    """
    index = {forecast["event"]: forecast for forecast in site.forecasts()}
    changed = 0

    def publish(entry: dict[str, Any]) -> None:
        nonlocal changed
        index[entry["event"]] = entry
        site.put_forecast(entry)
        changed += 1

    listed = usgs.events(now - REVISIT, now, MIN_MAGNITUDE)
    for source, event in _candidates(listed, site.quakes(), now):
        if stopping():
            return changed
        known = _known(index.values(), event)
        run = _run(usgs, coast, source, event, known, revision)
        if run is None:
            continue
        key, mechanism, trigger = run
        entry = _queue(site, key, event, mechanism, trigger, revision)
        publish(entry)
        logger.info(
            "queued the forecast of %s (M%.1f, %s) with the %s fault",
            entry["event"],
            event.magnitude,
            source.upper(),
            entry["fault"],
        )

    for entry in list(index.values()):
        if stopping():
            return changed
        if entry["status"] in FINAL:
            continue
        followed = _follow(site, entry)
        if followed != entry:
            publish(followed)
    return changed


def _run(
    usgs: Usgs,
    coast: Coast,
    source: Source,
    event: Event,
    known: dict[str, Any] | None,
    revision: str,
) -> tuple[str, Mechanism | None, Trigger | None] | None:
    """Return the key, mechanism and trigger of the run `event` needs, or
    None when it needs none.

    A new event runs when it is near the sea. A forecast that ran on the
    table fault runs again, under its own key, once USGS has a tensor. One that
    failed on another revision runs again on this one.
    """
    if known is None:
        sea = coast(event.lon, event.lat)
        if sea is None:
            return None
        mechanism = usgs.mechanism(event.id) if source == "usgs" else None
        trigger = Trigger(
            source=source,
            magnitude=event.magnitude,
            depth=event.depth,
            sea=round(sea, 1),
        )
        return event.id, mechanism, trigger
    retry = known["status"] == "failed" and known["simulation_id"] != simulation_id(
        known["event"], known["fault"], revision
    )
    if not retry and (known["fault"] != "table" or source != "usgs"):
        return None
    mechanism = usgs.mechanism(event.id) if source == "usgs" else None
    if mechanism is None:
        if not retry:
            return None
        used = known.get("mechanism")
        mechanism = None if used is None else Mechanism.model_validate(used)
    previous = known.get("trigger")
    kept = None if previous is None else Trigger.model_validate(previous)
    return known["event"], mechanism, kept


def _candidates(
    listed: list[Event], quakes: list[dict[str, Any]], now: datetime
) -> list[tuple[Source, Event]]:
    """Return the events that pass the thresholds, newest first.

    An IGP quake that matches a USGS event is left out: USGS gives the moment
    tensor and the magnitude type.
    """
    igp = [
        event
        for event in map(_igp, quakes)
        if not any(_same(event, other.origin, other.lon, other.lat) for other in listed)
    ]
    sourced: list[tuple[Source, Event]] = [
        *(("usgs", event) for event in listed),
        *(("igp", event) for event in igp),
    ]
    return sorted(
        (
            (source, event)
            for source, event in sourced
            if now - REVISIT <= event.origin <= now
            and event.magnitude >= MIN_MAGNITUDE
            and event.depth <= MAX_DEPTH
            and reaches(event.lon, event.lat)
        ),
        key=lambda pair: pair[1].origin,
        reverse=True,
    )


def _igp(quake: dict[str, Any]) -> Event:
    """Return an IGP quake summary as an event; IGP gives depth in metres."""
    return Event(
        id=f"igp{quake['number']}",
        origin=datetime.fromisoformat(quake["origin"]),
        lon=quake["lon"],
        lat=quake["lat"],
        depth=quake["depth"] / 1000.0,
        magnitude=quake["magnitude"],
        magnitude_type="",
        place="",
    )


def _known(entries: Iterable[dict[str, Any]], event: Event) -> dict[str, Any] | None:
    """Return the forecast of the same earthquake, the closest in time."""
    same = [
        entry
        for entry in entries
        if _same(event, _origin(entry), entry["lon"], entry["lat"])
    ]
    return min(
        same,
        key=lambda entry: abs((_origin(entry) - event.origin).total_seconds()),
        default=None,
    )


def _origin(entry: dict[str, Any]) -> datetime:
    return datetime.fromisoformat(entry["origin"])


def _same(event: Event, origin: datetime, lon: float, lat: float) -> bool:
    return (
        abs((event.origin - origin).total_seconds()) <= SAME_SECONDS
        and kilometres(event.lon, event.lat, lon, lat) <= SAME_KM
    )


def _queue(
    site: Site,
    key: str,
    event: Event,
    mechanism: Mechanism | None,
    trigger: Trigger | None,
    revision: str,
) -> dict[str, Any]:
    fault: Fault = "table" if mechanism is None else "usgs"
    job = simulation_id(key, fault, revision)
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
        status = site.submit(job, data)
    except SiteError as refused:
        status, error = "failed", str(refused)
    return ForecastSummary(
        event=key,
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
        trigger=trigger,
        updated_at=_stamp(datetime.now(UTC)),
    ).model_dump(mode="json")


def _follow(site: Site, entry: dict[str, Any]) -> dict[str, Any]:
    """Return the entry with its job's progress."""
    job = entry["simulation_id"]
    try:
        state = site.job(job)
        files = site.outputs(job) if state["status"] == "completed" else {}
    except SiteError as error:
        return _updated(entry, status="failed", error=str(error))
    update: dict[str, Any] = {
        "status": state["status"],
        "calculation": state.get("calculation"),
        "travel_times": state.get("travel_times"),
        "error": state.get("error"),
    }
    if files:
        update["files"] = sorted(files)
    return _updated(entry, **update)


def _updated(entry: dict[str, Any], **update: Any) -> dict[str, Any]:
    if all(entry.get(key) == value for key, value in update.items()):
        return entry
    return {**entry, **update, "updated_at": _stamp(datetime.now(UTC))}


def _stamp(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
