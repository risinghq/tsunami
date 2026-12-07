"""A map of the shaking an earthquake caused, conditioned on its records.

The map starts from Zhao et al. (2006) and moves it toward what the stations
recorded, as Worden et al. (2018, doi:10.1785/0120170201) describe for USGS
ShakeMap. The mean of the station residuals, shrunk by how few stations there
are, shifts the whole map: the event term. What remains at each station is
kriged into its surroundings with the correlation of Jayaram and Baker (2009,
doi:10.1002/eqe.922), which keeps a station's influence within some tens of
kilometres. With no station the map is the model's median.

Every cell takes the same site class, VS30, because Peru has no measured
Vs30 map. Site effects at a station therefore stay in its residual and
spread only as far as the correlation carries them.
"""

import json
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from tsunami import gridfile
from tsunami.source.geo import EARTH_RADIUS, Array
from tsunami.strongmotion.aceldat import Event
from tsunami.strongmotion.gmpe import Regime, zhao2006
from tsunami.strongmotion.intensity import LARGER, intensity
from tsunami.strongmotion.motion import highpassed
from tsunami.strongmotion.record import Record
from tsunami.strongmotion.spectra import spectrum

# Reference rock, Zhao's class C1.
VS30 = 760.0
SPACING = 0.02
MOST_CELLS = 400
# PGA in m/s² near intensity 2: the map reaches as far as the median does.
FLOOR = 0.014
NEAREST = 100e3
FARTHEST = 1000e3
# Degrees kept around the outermost station.
MARGIN = 0.1
# Added to the station correlation's diagonal: measurement noise, and what
# keeps two stations at one site from making it singular.
NOISE = 0.05
# Step of the distances searched for the region's radius.
RADIUS_STEP = 5e3
_COLOURS = [
    "#FFFFFF",
    "#BFCCFF",
    "#A0E6FF",
    "#80FFFF",
    "#7AFF93",
    "#FFFF00",
    "#FFC800",
    "#FF9100",
    "#FF0000",
    "#C80000",
]


@dataclass(frozen=True)
class Observation:
    """The geometric mean of a station's two horizontals, in m/s²."""

    station: str
    lon: float
    lat: float
    value: float


@dataclass(frozen=True)
class Residual:
    """An observation beside the model's unconditioned median there."""

    observation: Observation
    predicted: float
    distance: float

    @property
    def ln(self) -> float:
        return float(np.log(self.observation.value / self.predicted))


@dataclass(frozen=True)
class Shaking:
    """A conditioned map: ln median and ln sigma on a lon-lat grid.

    median and sigma have rows by lat, south to north, and columns by lon.
    The median is of the geometric-mean horizontal in ln m/s².
    """

    event: Event
    period: float
    lon: Array
    lat: Array
    median: Array
    sigma: Array
    residuals: list[Residual]


def observe(record: Record, period: float = 0.0) -> Observation:
    """Measure PGA, or PSA at period seconds, from a record's horizontals."""
    peaks = [
        _peak(highpassed(component, record.step), record.step, period)
        for component in (record.north, record.east)
    ]
    return Observation(
        record.station, record.lon, record.lat, float(np.sqrt(np.prod(peaks)))
    )


def shakemap(
    event: Event,
    regime: Regime,
    observations: list[Observation],
    period: float = 0.0,
    vs30: float = VS30,
) -> Shaking:
    """Return the shaking map of an event, conditioned on the observations."""
    lon, lat = _grid(event, regime, observations, vs30)
    cells_lon, cells_lat = np.meshgrid(lon, lat)

    def predict(lons: Array, lats: Array) -> tuple[Array, float, float]:
        distance = _hypocentral(event, lons, lats)
        model = zhao2006(period, regime, event.magnitude, event.depth, distance, vs30)
        return model.median, model.between, model.within

    median, tau, phi = predict(cells_lon, cells_lat)
    if not observations:
        total = float(np.hypot(tau, phi))
        return Shaking(
            event, period, lon, lat, median, np.full(median.shape, total), []
        )

    stations_lon = np.array([o.lon for o in observations])
    stations_lat = np.array([o.lat for o in observations])
    at_stations, _, _ = predict(stations_lon, stations_lat)
    distances = _hypocentral(event, stations_lon, stations_lat)
    residuals = [
        Residual(o, float(np.exp(m)), float(d))
        for o, m, d in zip(observations, at_stations, distances, strict=True)
    ]
    r = np.array([res.ln for res in residuals])
    shift, shift_variance = _event_term(r, tau, phi)
    within = r - shift

    rho = _correlation(period)
    between_stations = rho(
        _haversine(
            stations_lon[:, None], stations_lat[:, None], stations_lon, stations_lat
        )
    )
    between_stations += NOISE * np.eye(r.size)
    to_stations = rho(
        _haversine(
            cells_lon[..., None], cells_lat[..., None], stations_lon, stations_lat
        )
    )
    # The correlation is symmetric, so each cell's weights are k R⁻¹.
    flat = to_stations.reshape(-1, r.size)
    weights = np.linalg.solve(between_stations, flat.T).T.reshape(to_stations.shape)
    conditioned = median + shift + weights @ within
    explained = np.einsum("...i,...i->...", weights, to_stations)
    variance = shift_variance + phi**2 * np.clip(1.0 - explained, 0.0, None)
    return Shaking(event, period, lon, lat, conditioned, np.sqrt(variance), residuals)


def write(shaking: Shaking, folder: Path) -> None:
    """Write the grids, the stations and, for PGA, an intensity map spec.

    `pga` or `psa<period>` holds the median in m/s² and `<name>-sigma` its ln
    sigma, and `<name>.geojson` the stations. For PGA, `mmi` holds the intensity
    and `map.json` draws it with tidemap. Each period has its own names, so all
    of an event's periods can share one folder.
    """
    folder.mkdir(parents=True, exist_ok=True)
    pga = shaking.period == 0.0
    name = "pga" if pga else f"psa{shaking.period:g}"
    gridfile.write(
        folder / name, shaking.lon, shaking.lat, np.exp(shaking.median), "m/s²"
    )
    gridfile.write(
        folder / f"{name}-sigma", shaking.lon, shaking.lat, shaking.sigma, "ln"
    )
    (folder / f"{name}.geojson").write_text(
        json.dumps(_stations(shaking.residuals, pga=pga)) + "\n"
    )
    if pga:
        mmi = intensity(LARGER * np.exp(shaking.median))
        gridfile.write(folder / "mmi", shaking.lon, shaking.lat, mmi, "MMI")
        (folder / "map.json").write_text(json.dumps(_spec(shaking), indent=2) + "\n")


def _peak(acceleration: Array, step: float, period: float) -> float:
    if period == 0.0:
        return float(np.abs(acceleration).max())
    return float(spectrum(acceleration, step, np.array([period]))[0])


def _event_term(r: Array, tau: float, phi: float) -> tuple[float, float]:
    """Return the mean residual shrunk toward 0, and its variance."""
    denominator = r.size * tau**2 + phi**2
    return float(tau**2 * r.sum() / denominator), tau**2 * phi**2 / denominator


def _correlation(period: float) -> Callable[[Array], Array]:
    """Return rho(h) for h in metres: Jayaram and Baker's case 1."""
    span = 8.5 + 17.2 * period if period < 1.0 else 22.0 + 3.7 * period
    return lambda h: np.exp(-3.0 * h / (span * 1e3))


def _grid(
    event: Event, regime: Regime, observations: list[Observation], vs30: float
) -> tuple[Array, Array]:
    radius = _radius(event, regime, vs30)
    dlat = np.degrees(radius / EARTH_RADIUS)
    dlon = dlat / np.cos(np.radians(event.lat))
    west, east = event.lon - dlon, event.lon + dlon
    south, north = event.lat - dlat, event.lat + dlat
    for o in observations:
        west, east = min(west, o.lon - MARGIN), max(east, o.lon + MARGIN)
        south, north = min(south, o.lat - MARGIN), max(north, o.lat + MARGIN)
    spacing = max(SPACING, (east - west) / MOST_CELLS, (north - south) / MOST_CELLS)
    lon = np.arange(west, east + spacing / 2, spacing)
    lat = np.arange(south, north + spacing / 2, spacing)
    return lon, lat


def _radius(event: Event, regime: Regime, vs30: float) -> float:
    """Return the epicentral distance where the PGA median falls to FLOOR."""
    epicentral = np.arange(0.0, FARTHEST + RADIUS_STEP, RADIUS_STEP)
    distance = np.hypot(epicentral, event.depth)
    median = zhao2006(0.0, regime, event.magnitude, event.depth, distance, vs30).median
    above = epicentral[np.exp(median) >= FLOOR]
    reach = float(above.max()) if above.size else 0.0
    return float(np.clip(reach, NEAREST, FARTHEST))


def _hypocentral(event: Event, lon: Array, lat: Array) -> Array:
    return np.hypot(_haversine(lon, lat, event.lon, event.lat), event.depth)


def _haversine(
    lon1: Array, lat1: Array, lon2: Array | float, lat2: Array | float
) -> Array:
    """Return great-circle distances in metres; the arguments broadcast."""
    phi1, phi2 = np.radians(lat1), np.radians(lat2)
    dphi = phi2 - phi1
    dlambda = np.radians(np.asarray(lon2) - lon1)
    a = np.sin(dphi / 2) ** 2 + np.cos(phi1) * np.cos(phi2) * np.sin(dlambda / 2) ** 2
    distance: Array = 2 * EARTH_RADIUS * np.arcsin(np.sqrt(np.clip(a, 0.0, 1.0)))
    return distance


def _stations(residuals: list[Residual], *, pga: bool) -> dict[str, object]:
    features = []
    for res in residuals:
        o = res.observation
        properties: dict[str, object] = {
            "station": o.station,
            "observed": o.value,
            "predicted": res.predicted,
            "residual": res.ln,
            "distance": res.distance,
        }
        if pga:
            properties["intensity"] = float(intensity(np.array([LARGER * o.value]))[0])
        features.append(
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [o.lon, o.lat]},
                "properties": properties,
            }
        )
    return {"type": "FeatureCollection", "features": features}


def _spec(shaking: Shaking) -> dict[str, object]:
    """Return a tidemap spec that draws the intensity grid of a folder."""
    event = shaking.event
    span = float(shaking.lon[-1] - shaking.lon[0])
    return {
        "projection": {"kind": "mercator"},
        "region": {
            "west": float(shaking.lon[0]),
            "east": float(shaking.lon[-1]),
            "south": float(shaking.lat[0]),
            "north": float(shaking.lat[-1]),
        },
        "width_mm": 160,
        "title": f"M{event.magnitude:.1f} {np.datetime_as_string(event.origin, unit='s')} UTC",
        "layers": [
            {
                "kind": "grid",
                "path": "mmi",
                "ramp": _COLOURS,
                "range": [1, 10],
                "legend": "Intensity (MMI)",
            },
            {
                "kind": "contours",
                "path": "mmi",
                "interval": 1,
                "pen": {"width_pt": 0.4, "color": "#404040"},
            },
            {
                "kind": "coast",
                "borders": {"width_pt": 0.4, "color": "#606060", "dash": [2, 2]},
            },
            {
                "kind": "markers",
                "shape": "triangle",
                "size_mm": 2.5,
                "fill": "#1F4E9A",
                "pen": {"width_pt": 0.3, "color": "#FFFFFF"},
                "points": [
                    {
                        "lon": r.observation.lon,
                        "lat": r.observation.lat,
                        "label": r.observation.station,
                    }
                    for r in shaking.residuals
                ],
            },
            {
                "kind": "markers",
                "shape": "circle",
                "size_mm": 3.5,
                "fill": "#000000",
                "pen": {"width_pt": 0.6, "color": "#FFFFFF"},
                "points": [{"lon": event.lon, "lat": event.lat}],
            },
        ],
        "frame": {"annotate": _annotate(span), "sides": "WSen"},
    }


def _annotate(span: float) -> float:
    """Return a round tick interval that gives about four labels across span."""
    for step in (0.25, 0.5, 1.0, 2.0, 5.0, 10.0):
        if span / step <= 5:
            return step
    return 10.0
