from typing import TypedDict

from tsdhn.legacy.fault_plane import FaultPlane, Hypocentre
from tsdhn.legacy.fixed_width import rounded
from tsdhn.utils.geo import to_0_360

__all__ = ["MecaSpec", "meca_spec"]


class MecaSpec(TypedDict):
    """The focal mechanism the maps draw, at the epicentre."""

    longitude: float  # degrees, 0..360
    latitude: float
    depth: float  # km
    strike: float
    dip: float
    rake: float
    magnitude: float


def meca_spec(source: Hypocentre, plane: FaultPlane) -> MecaSpec:
    """The mechanism at two decimals, as `meca.dat` gave it to the maps."""
    return {
        "longitude": rounded(to_0_360(source.lon), 2),
        "latitude": rounded(source.lat, 2),
        "depth": rounded(source.depth_km, 2),
        "strike": rounded(plane.strike, 2),
        "dip": rounded(plane.dip, 2),
        "rake": rounded(plane.rake, 2),
        "magnitude": rounded(source.mw, 2),
    }
