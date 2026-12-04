"""Where the legacy model places its fault: a port of `model/fault_plane.f90`."""

import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from tsdhn.calculator import (
    average_slip,
    calculate_rectangle_parameters,
    nearest_focal_mechanism,
    rupture_dimensions,
)
from tsdhn.constants import FAULT_PLANE_KILOMETERS_PER_DEGREE
from tsdhn.domain import EarthquakeInput
from tsdhn.fixed_width import rounded
from tsdhn.utils.geo import to_0_360

__all__ = ["FaultPlane", "Hypocentre", "Window", "fault_plane"]

# Peru's large earthquakes are thrusts on the subduction interface, and the
# mecfoc table gives no rake.
RAKE = 90.0


@dataclass(frozen=True)
class Hypocentre:
    """The source as the legacy stages read it from `hypo.dat`."""

    lon: float  # degrees, -180..180, two decimals
    lat: float  # degrees, two decimals
    depth_km: float  # whole kilometres
    mw: float  # one decimal

    @classmethod
    def of(cls, data: EarthquakeInput) -> Hypocentre:
        return cls(
            lon=rounded(data.lon0, 2),
            lat=rounded(data.lat0, 2),
            depth_km=rounded(data.h, 0),
            mw=rounded(data.Mw, 1),
        )


@dataclass(frozen=True)
class Window:
    """The deformation window: 1-based, inclusive indices of the model grid."""

    ids: int
    ide: int
    jds: int
    jde: int

    @property
    def slices(self) -> tuple[slice, slice]:
        return slice(self.ids - 1, self.ide), slice(self.jds - 1, self.jde)


@dataclass(frozen=True)
class FaultPlane:
    """The rectangular fault the Okada stage deforms the sea floor with."""

    # 1-based grid cell of the fault's reference corner.
    i0: int
    j0: int
    slip_m: float
    length_m: float
    width_m: float
    strike: float
    dip: float
    rake: float
    top_depth_m: float
    window: Window


def fault_plane(source: Hypocentre, model_dir: Path) -> FaultPlane:
    """Place the fault the mecfoc table gives for `source` on the model grid."""
    xep = to_0_360(source.lon)
    l_km, w_km = rupture_dimensions(source.mw)
    _, slip_m = average_slip(source.mw, l_km, w_km)

    mecfoc = np.loadtxt(model_dir / "mecfoc.dat")
    strike, dip = nearest_focal_mechanism(mecfoc, source.lon, source.lat)

    rect, _ = calculate_rectangle_parameters(
        l_km, w_km, source.lon, source.lat, strike, dip
    )
    xo, yo = float(rect["xo"]), float(rect["yo"])

    xa = np.loadtxt(model_dir / "bathy/xa.dat")
    ya = np.loadtxt(model_dir / "bathy/ya.dat")
    if xep < xa[0]:
        raise RuntimeError(
            f"Epicenter is outside the computational grid (xep={xep} < xa[0]={xa[0]})"
        )

    return FaultPlane(
        i0=_nearest(xa, to_0_360(xo)),
        j0=_nearest(ya, yo),
        slip_m=slip_m,
        length_m=l_km * 1000.0,
        width_m=w_km * 1000.0,
        strike=strike,
        dip=dip,
        rake=RAKE,
        top_depth_m=_top_depth_m(source, xo, yo, strike, dip),
        window=_window(xa, ya, xep, source.lat, l_km, source.mw),
    )


def _nearest(axis: np.ndarray, value: float) -> int:
    """The 1-based index of the grid line nearest `value`."""
    return int(np.argmin(np.abs(axis - value))) + 1


def _window(
    xa: np.ndarray, ya: np.ndarray, xep: float, yep: float, l_km: float, mw: float
) -> Window:
    cte = 1.4 if mw > 8.0 else 2.8
    off = cte * l_km / FAULT_PLANE_KILOMETERS_PER_DEGREE
    # The Fortran assignment truncates each geographic bound before snapping.
    return Window(
        ids=_nearest(xa, int(xep - off)),
        ide=_nearest(xa, int(xep + off)),
        jds=_nearest(ya, int(yep - off)),
        jde=_nearest(ya, int(yep + off)),
    )


def _top_depth_m(
    source: Hypocentre, xo: float, yo: float, strike: float, dip: float
) -> float:
    """The depth of the fault's upper edge below the reference corner."""
    delta_x = (source.lon - xo) * FAULT_PLANE_KILOMETERS_PER_DEGREE
    delta_y = (source.lat - yo) * FAULT_PLANE_KILOMETERS_PER_DEGREE
    h_km = source.depth_km - (
        delta_x * math.cos(math.radians(-strike))
        + delta_y * math.sin(math.radians(-strike))
    ) * math.tan(math.radians(dip))
    # The active Fortran reference substitutes 5000 m for a negative depth.
    return h_km * 1000.0 if h_km >= 0 else 5000.0
