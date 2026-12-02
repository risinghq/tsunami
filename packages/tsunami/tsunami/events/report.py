"""Write a run's comparison as JSON and as a markdown table."""

import dataclasses
import math
from typing import Any

from tsunami.events.run import Outcome, Station


def as_dict(outcome: Outcome) -> dict[str, Any]:
    """Return the run as plain values; NaN becomes None."""
    event = outcome.event
    return {
        "event": event.name,
        "title": event.title,
        "origin": str(event.origin),
        "source": outcome.source,
        "subfaults": outcome.subfaults,
        "dt": outcome.dt,
        "hours": event.hours,
        "skipped": outcome.skipped,
        "stations": [_station(s) for s in outcome.stations],
    }


def table(outcome: Outcome) -> str:
    """Return one markdown row per gauge: NCEI, model and the recorded waveform.

    Times are minutes after the origin and heights centimetres. Lag is
    positive when the model arrives late. A record's own arrival stays in
    the JSON only: background noise of a centimetre or more trips the
    threshold at the start of most comparison windows.
    """
    lines = [
        "| Gauge | Kind | Depth (m) | Arrival NCEI | Arrival model "
        "| Height NCEI | Peak model | Peak record | Lag | Correlation | RMS |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: "
        "| ---: | ---: | ---: |",
    ]
    for s in outcome.stations:
        fit = s.fit
        lines.append(
            "| "
            + " | ".join(
                [
                    s.name,
                    s.kind,
                    f"{s.placement.depth:.0f}",
                    _minutes(s.ncei_arrival),
                    _minutes(s.model_arrival),
                    _cm(s.ncei_height),
                    _cm(fit.peak_model if fit else s.model_height),
                    _cm(fit.peak_observed) if fit else "",
                    _minutes(fit.lag) if fit else "",
                    f"{fit.correlation:.2f}" if fit else "",
                    _cm(fit.rms) if fit else "",
                ]
            )
            + " |"
        )
    return "\n".join(lines)


def _station(station: Station) -> dict[str, Any]:
    placement = station.placement
    row: dict[str, Any] = _plain(
        {
            "name": station.name,
            "kind": station.kind,
            "lon": placement.gauge.lon,
            "lat": placement.gauge.lat,
            "cell_depth": placement.depth,
            "cell_distance": placement.distance,
            "ncei_arrival": station.ncei_arrival,
            "ncei_height": station.ncei_height,
            "model_arrival": station.model_arrival,
            "model_height": station.model_height,
            "fit": dataclasses.asdict(station.fit) if station.fit else None,
        }
    )
    return row


def _plain(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items()}
    if isinstance(value, float) and math.isnan(value):
        return None
    return value


def _minutes(seconds: float) -> str:
    return "" if math.isnan(seconds) else f"{seconds / 60:.0f}"


def _cm(metres: float) -> str:
    return "" if math.isnan(metres) else f"{100 * metres:.0f}"
