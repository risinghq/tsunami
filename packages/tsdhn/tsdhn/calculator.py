"""Source parameters and approximate port arrival times."""

from collections.abc import Callable
from pathlib import Path
from typing import Any, cast

import numpy as np
from scipy.interpolate import RegularGridInterpolator
from scipy.io import loadmat

from tsdhn.constants import (
    FAULT_PLANE_KILOMETERS_PER_DEGREE,
    STANDARD_GRAVITY_M_PER_S2,
    TSUNAMI_MODEL_EARTH_RADIUS_KM,
)
from tsdhn.domain import (
    CalculationResponse,
    EarthquakeInput,
    TsunamiTravelResponse,
)
from tsdhn.runtime import RuntimeContext, validate_model_dir
from tsdhn.stations import load_stations
from tsdhn.utils.geo import (
    calculate_distance_to_coast,
    determine_epicenter_location,
    determine_tsunami_warning,
    format_arrival_time,
    to_0_360,
)

# Legacy corner formulas use 60 nautical miles per degree.
NM_CONVERSION = 60 * 1853

# Rigidity (N/m^2). Matches model/fault_plane.f90.
RIGIDITY_N_PER_M2 = 4.0e10


def rupture_dimensions(Mw: float) -> tuple[float, float]:
    """Return Papazachos et al. (2004) rupture length and width in km."""
    L = 10 ** (0.55 * Mw - 2.19)
    W = 10 ** (0.31 * Mw - 0.63)
    return L, W


def average_slip(Mw: float, L: float, W: float) -> tuple[float, float]:
    """Hanks and Kanamori moment magnitude relation, solved for slip.

    L, W in km. Returns (M0, D): seismic moment (N*m), average dislocation
    (m).
    """
    M0 = 10 ** (1.5 * Mw + 9.1)
    D = M0 / (RIGIDITY_N_PER_M2 * (L * 1000) * (W * 1000))
    return M0, D


def calculate_rectangle_parameters(
    L: float,
    W: float,
    lon0: float,
    lat0: float,
    azimuth: float,
    dip: float,
    on_checkpoint: Callable[[str, Any], None] | None = None,
) -> tuple[dict[str, float], list[dict[str, float]]]:
    """Return the MATLAB-compatible fault-plane parameters and corners.

    The optional `on_checkpoint` callback receives each named intermediate in
    calculation order.
    """

    def checkpoint(name: str, value: Any) -> None:
        if on_checkpoint is not None:
            on_checkpoint(name, value)

    L1 = L * 1000
    checkpoint("L1", L1)
    W1 = W * 1000 * np.cos(np.deg2rad(dip))
    checkpoint("W1", W1)
    beta = np.degrees(np.arctan(W1 / L1))
    checkpoint("beta", beta)
    alfa = azimuth - 270
    checkpoint("alfa", alfa)
    h1 = np.hypot(L1, W1)
    checkpoint("h1", h1)

    params = {
        "L1": L1,
        "W1": W1,
        "beta": beta,
        "alfa": alfa,
        "h1": h1,
        "a1": 0.5 * h1 * np.sin(np.deg2rad(alfa + beta)) / 1000,
        "b1": 0.5 * h1 * np.cos(np.deg2rad(alfa + beta)) / 1000,
        # Use the longitude frame expected by the legacy grid.
        "xo": lon0
        + (0.5 * h1 * np.cos(np.deg2rad(alfa + beta)) / 1000)
        / FAULT_PLANE_KILOMETERS_PER_DEGREE,
        "yo": lat0
        - (0.5 * h1 * np.sin(np.deg2rad(alfa + beta)) / 1000)
        / FAULT_PLANE_KILOMETERS_PER_DEGREE,
    }
    checkpoint("a1", params["a1"])
    checkpoint("b1", params["b1"])
    checkpoint("xo", params["xo"])
    checkpoint("yo", params["yo"])

    # Legacy geometry expresses fault-plane offsets in degree-space nautical miles.
    angles = -np.radians([(azimuth - 90), azimuth])

    r = np.array([L1, W1]) / NM_CONVERSION

    sx = (
        r[0] * np.cos(angles[0]) * np.array([0, 1, 1, 0, 0])
        + r[1] * np.cos(angles[1]) * np.array([0, 0, 1, 1, 0])
    ) + params["xo"]

    sy = (
        r[0] * np.sin(angles[0]) * np.array([0, 1, 1, 0, 0])
        + r[1] * np.sin(angles[1]) * np.array([0, 0, 1, 1, 0])
    ) + params["yo"]

    corners = [{"lon": x, "lat": y} for x, y in zip(sx, sy, strict=False)]
    checkpoint(
        "corners", np.array([[corner["lon"], corner["lat"]] for corner in corners])
    )

    return params, corners


def nearest_focal_mechanism(
    mecfoc: np.ndarray, lon: float, lat: float
) -> tuple[float, float]:
    """Return (strike, dip) of the Global CMT mechanism nearest the epicenter.

    The inputs omit strike. Distances are planar degrees with the longitude
    difference taken around the circle, so neither the antimeridian nor the
    Greenwich meridian is a discontinuity.
    """
    dlon = np.abs(to_0_360(mecfoc[:, 0]) - to_0_360(lon))
    dlon = np.minimum(dlon, 360.0 - dlon)
    closest = int(np.argmin(np.hypot(dlon, mecfoc[:, 1] - lat)))
    return float(mecfoc[closest, 2]), float(mecfoc[closest, 3])


class TsunamiCalculator:
    def __init__(self, model_dir: Path | None = None) -> None:
        self.model_dir = (
            validate_model_dir(model_dir.resolve())
            if model_dir is not None
            else RuntimeContext.resolve().model_dir
        )
        pacifico = loadmat(self.model_dir / "pacifico.mat")
        # Model bathymetry uses 0..360 longitudes; inputs use -180..180.
        lon = pacifico["xa"].flatten() - 360
        lat = pacifico["ya"].flatten()
        depth = pacifico["A"]
        if lat[0] > lat[-1]:
            lat = lat[::-1]
            depth = depth[::-1, :]
        self.bathy_interpolator = RegularGridInterpolator(
            (lat, lon), depth, bounds_error=False, fill_value=None
        )
        self.coast = loadmat(self.model_dir / "maper1.mat")["A"][:, :2]
        self.mechanism_data = np.loadtxt(self.model_dir / "mecfoc.dat")
        self.stations = load_stations()

    def calculate_earthquake_parameters(
        self, data: EarthquakeInput
    ) -> CalculationResponse:
        L, W = rupture_dimensions(data.Mw)  # km
        M0, D = average_slip(data.Mw, L, W)  # N*m, m
        azimuth, dip = nearest_focal_mechanism(
            self.mechanism_data, data.lon0, data.lat0
        )
        rect_params, rect_corners = calculate_rectangle_parameters(
            L, W, data.lon0, data.lat0, azimuth, dip
        )
        distance_to_coast = calculate_distance_to_coast(
            self.coast, data.lon0, data.lat0
        )
        h0 = float(self.bathy_interpolator((data.lat0, data.lon0)))
        return CalculationResponse(
            length=L,
            width=W,
            dislocation=D,
            seismic_moment=M0,
            tsunami_warning=determine_tsunami_warning(
                data.Mw, data.h, h0, distance_to_coast
            ),
            distance_to_coast=distance_to_coast,
            azimuth=azimuth,
            dip=dip,
            epicenter_location=determine_epicenter_location(h0, distance_to_coast),
            rectangle_parameters=rect_params,
            rectangle_corners=rect_corners,
        )

    def calculate_tsunami_travel_times(
        self, data: EarthquakeInput
    ) -> TsunamiTravelResponse:
        hhmm = cast(str, data.hhmm)
        dia = cast(str, data.dia)
        arrival_times: dict[str, str] = {}
        distances: dict[str, float] = {}
        time0 = float(hhmm[:2]) + float(hhmm[2:]) / 60  # Decimal hours

        for station in self.stations:
            try:
                distance, travel_time = self._calculate_travel_time(
                    data.lon0, data.lat0, station.lon, station.lat, time0
                )
                arrival_times[station.name] = format_arrival_time(travel_time, dia)
                distances[station.name] = distance
            except ValueError, IndexError:
                continue

        return TsunamiTravelResponse(
            arrival_times=arrival_times,
            distances=distances,
            epicenter_info={
                "date": dia,
                "time": hhmm,
                "latitude": f"{data.lat0:.2f}",
                "longitude": f"{data.lon0:.2f}",
                "depth": f"{data.h:.0f}",
                "magnitude": f"{data.Mw:.1f}",
            },
        )

    def _calculate_travel_time(
        self, lon0: float, lat0: float, port_lon: float, port_lat: float, time0: float
    ) -> tuple[float, float]:
        t1 = np.pi / 2 - np.radians(lat0)
        f1 = np.radians(lon0)
        t2 = np.pi / 2 - np.radians(port_lat)
        f2 = np.radians(port_lon)

        cos_alpha = np.sin(t1) * np.sin(t2) * np.cos(f1 - f2) + np.cos(t1) * np.cos(t2)
        alpha = np.arccos(np.clip(cos_alpha, -1, 1))
        distance = TSUNAMI_MODEL_EARTH_RADIUS_KM * alpha

        # Far-field and outside-Peru paths use empirical speed shortcuts.
        if distance >= 750:
            travel_time = distance / 790 + 0.2
        elif not (-19 <= lat0 <= 0):
            travel_time = distance / 700
        else:
            n_points = 100
            delta = np.degrees(alpha) / n_points
            vu = np.array([port_lon - lon0, port_lat - lat0]) / distance * 110

            indices = np.arange(n_points + 1)[:, None]

            # The interpolator takes (lat, lon), while path points are (lon, lat).
            path_points = np.array([lon0, lat0]) + indices * delta * vu
            bath_points = path_points[:, [1, 0]]
            h = np.abs(self.bathy_interpolator(bath_points))
            v = np.sqrt(STANDARD_GRAVITY_M_PER_S2 * h) * 3.6  # Velocity in km/h

            delta_dist = (alpha / n_points) * TSUNAMI_MODEL_EARTH_RADIUS_KM
            y = 1 / v
            integral = (
                delta_dist
                / 3
                * (y[0] + y[-1] + 4 * y[1:-1:2].sum() + 2 * y[2:-1:2].sum())
            )

            travel_time = 0.5 * integral

            if travel_time > 3.0:
                travel_time = distance / 733 + 0.25
            elif 1.4 < travel_time < 3.0:
                travel_time = distance / 690 + 0.2

        return distance, travel_time + time0
