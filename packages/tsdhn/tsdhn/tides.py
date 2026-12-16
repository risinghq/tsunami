"""The tide at the stations, from constants fitted to the IOC gauges.

`fit_gauge` fits a gauge's record, and `tsdhn tides fit` writes the constants
of every station's gauge to `tsdhn/data/tides.json`. A forecast predicts the
tide from them at the instants of its station records.
"""

import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

from tsdhn.stations import Station
from tsunami.observations import Series, fetch, ioc_url, read_ioc
from tsunami.observations.series import Instants
from tsunami.scenario import Forecast
from tsunami.source.geo import Array
from tsunami.tide import Constituent, fit, mean_high_water, predict

__all__ = [
    "SENSORS",
    "TIDES_PATH",
    "GaugeTide",
    "fit_gauge",
    "fit_record",
    "load_tides",
    "read_record",
    "station_tides",
    "write_tides",
]

# The IOC sensors that measure sea level: radar and pressure. A gauge may
# carry both, and either may fail while the other keeps reporting.
SENSORS = ("rad", "prs")

TIDES_PATH = Path(__file__).parent / "data" / "tides.json"

# The IOC service answers up to about 45 days per request.
CHUNK = np.timedelta64(40, "D")

# A reading further than this many robust standard deviations from the fit is
# a spike or a gap filled with a constant, and the fit is redone without it.
CLIP = 5.0


@dataclass(frozen=True)
class GaugeTide:
    """A gauge's constants, the RMS of its fit and its mean high water.

    rms is the scatter in metres of the kept readings about the fit, which
    holds the surge and the instrument's noise. mhw is in metres above mean
    sea level.
    """

    sensor: str
    rms: float
    mhw: float
    constants: dict[str, Constituent]


def read_record(
    code: str, sensor: str, start: np.datetime64, end: np.datetime64, cache: Path
) -> Series:
    """Return one sensor's readings at a gauge from start to end.

    Each 40-day request is kept in cache as `{code}-{day}.json`, so a rerun
    reads the files instead of the service. A request without the sensor adds
    nothing.
    """
    times: list[Instants] = []
    heights: list[Array] = []
    end = end.astype("datetime64[s]")
    for first in np.arange(start.astype("datetime64[s]"), end, CHUNK):
        last = min(first + CHUNK, end)
        name = f"{code}-{first.astype('datetime64[D]')}.json"
        path = fetch(ioc_url(code, first, last), cache / name)
        try:
            part = read_ioc(path, sensor)
        except ValueError:
            continue
        keep = part.time < last
        times.append(part.time[keep])
        heights.append(part.height[keep])
    if not times:
        raise ValueError(f"no {sensor!r} readings for {code}")
    return Series(time=np.concatenate(times), height=np.concatenate(heights))


def fit_record(series: Series) -> tuple[dict[str, Constituent], float]:
    """Fit a record's tide, leaving out the readings far from it.

    Return the constants and the RMS of the kept readings about the fit. The
    scale of the residuals is their median absolute deviation, which the
    spikes being removed do not inflate.
    """
    keep = np.ones(series.time.shape, dtype=bool)
    while True:
        result = fit(series, keep)
        residual = series.height - result.curve(series.time)
        scale = 1.4826 * float(np.median(np.abs(residual[keep])))
        kept = np.abs(residual) <= CLIP * scale
        if np.array_equal(kept, keep):
            break
        keep = kept
    return dict(result.constants), float(np.sqrt(np.mean(residual[keep] ** 2)))


def fit_gauge(
    code: str, start: np.datetime64, end: np.datetime64, cache: Path
) -> GaugeTide:
    """Fit a gauge's tide from the sensor that records it best.

    The best sensor's predicted tide varies most against the scatter about
    its fit. A failed sensor that reports a flat line scatters little but
    records no tide, and a drifting one scatters as much as the tide.
    """
    best: tuple[float, str, dict[str, Constituent], float] | None = None
    for sensor in SENSORS:
        try:
            series = read_record(code, sensor, start, end, cache)
        except ValueError:
            continue
        constants, rms = fit_record(series)
        score = float(np.std(predict(constants, series.time))) / rms
        if best is None or score > best[0]:
            best = (score, sensor, constants, rms)
    if best is None:
        raise ValueError(f"no sea-level readings for {code}")
    _, sensor, constants, rms = best
    return GaugeTide(sensor, rms, mean_high_water(constants), constants)


def write_tides(path: Path, tides: dict[str, GaugeTide]) -> None:
    """Write the constants keyed by gauge, as `load_tides` reads them."""
    document = {
        code: {
            "sensor": t.sensor,
            "rms": round(t.rms, 4),
            "mhw": round(t.mhw, 4),
            "constituents": {
                name: [round(c.amplitude, 4), round(c.phase, 2)]
                for name, c in t.constants.items()
            },
        }
        for code, t in sorted(tides.items())
    }
    path.write_text(json.dumps(document, indent=2) + "\n")


def load_tides(path: Path = TIDES_PATH) -> dict[str, GaugeTide]:
    """Return the constants `write_tides` wrote, keyed by gauge."""
    return {
        code: GaugeTide(
            sensor=t["sensor"],
            rms=t["rms"],
            mhw=t["mhw"],
            constants={
                name: Constituent(amplitude=a, phase=g)
                for name, (a, g) in t["constituents"].items()
            },
        )
        for code, t in json.loads(path.read_text(encoding="utf-8")).items()
    }


def station_tides(
    origin: datetime,
    result: Forecast,
    stations: Sequence[Station],
    tides: dict[str, GaugeTide],
) -> dict[str, object]:
    """Return the tide at each station a forecast recorded.

    Each station gets the predicted tide at the forecast's samples and its
    gauge's mean high water, the tide to plan against when the origin is not
    known yet. For each of the two, `levels` gives the tide at the wave's
    arrival (None where none arrived) and the highest sum of tide and wave.
    Heights are in metres about mean sea level.
    """
    by_name = {s.name: s for s in stations}
    instants = _instants(origin, result.time)
    document = []
    for column, arrival in enumerate(result.arrivals()):
        station = by_name.get(result.placements[column].gauge.name)
        if station is None:
            # A point of the user's own has no gauge, so no tide.
            continue
        gauge = tides[station.gauge]
        wave = result.records[:, column]
        tide = predict(gauge.constants, instants)
        predicted = None
        if arrival is not None:
            moment = _instants(origin, np.array([arrival]))
            predicted = float(predict(gauge.constants, moment)[0])
        document.append(
            {
                "name": station.name,
                "gauge": station.gauge,
                "mhw": round(gauge.mhw, 3),
                "series": [round(float(v), 3) for v in tide],
                "levels": {
                    "predicted": _level(predicted, float((tide + wave).max())),
                    "mhw": _level(
                        None if arrival is None else gauge.mhw,
                        gauge.mhw + float(wave.max()),
                    ),
                },
            }
        )
    return {
        "origin": origin.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "stations": document,
    }


def _level(arrival: float | None, highest: float) -> dict[str, float | None]:
    return {
        "arrival": None if arrival is None else round(arrival, 3),
        "highest": round(highest, 3),
    }


def _instants(origin: datetime, seconds: Array) -> Instants:
    start = np.datetime64(origin.astimezone(UTC).replace(tzinfo=None), "ms")
    return start + np.rint(seconds * 1000).astype("timedelta64[ms]")
