"""Surface displacement of rectangular dislocations (Okada 1985).

Okada, Y. (1985). Surface deformation due to shear and tensile faults in a
half-space. Bull. Seismol. Soc. Am., 75(4), 1135-1154. Equations (25)-(30)
give the displacements. The frame below is his: x along strike, y normal to
it with the fault rising toward +y, the origin above the lower edge's end where
the strike starts.

numba compiles the equations into one loop over the points, which sums the
four corners and the three kinds of dislocation without a temporary array.
"""

import math
from collections.abc import Iterable
from dataclasses import dataclass

import numba
import numpy as np

from tsunami.source.geo import Array, offsets
from tsunami.source.subfault import Subfault

# Guards, in metres, for the removable singularities Okada lists in his
# section 4. A cos(dip) below _COS_EPS takes the vertical-fault limits of (29).
_EPS = 1e-6
_COS_EPS = 1e-6


@dataclass(frozen=True, slots=True)
class Displacement:
    """East, north and up surface displacement in metres."""

    east: Array
    north: Array
    up: Array


def okada(
    subfault: Subfault, east: Array, north: Array, poisson: float = 0.25
) -> Displacement:
    """Return the displacement at points east and north metres from the centre.

    The offsets are taken from the point on the surface above the subfault's
    centre. Its `lon` and `lat` are not used.
    """
    east, north = np.broadcast_arrays(
        np.asarray(east, dtype=np.float64), np.asarray(north, dtype=np.float64)
    )
    strike = math.radians(subfault.strike)
    dip = math.radians(subfault.dip)
    rake = math.radians(subfault.rake)
    out = np.empty((3, east.size))
    _displace(
        np.ascontiguousarray(east).ravel(),
        np.ascontiguousarray(north).ravel(),
        math.sin(strike),
        math.cos(strike),
        math.sin(dip),
        math.cos(dip),
        subfault.length,
        subfault.width,
        subfault.depth,
        1.0 - 2.0 * poisson,
        -subfault.slip * math.cos(rake) / (2 * math.pi),
        -subfault.slip * math.sin(rake) / (2 * math.pi),
        subfault.opening / (2 * math.pi),
        out,
    )
    return Displacement(
        east=out[0].reshape(east.shape),
        north=out[1].reshape(east.shape),
        up=out[2].reshape(east.shape),
    )


def deformation(
    subfaults: Iterable[Subfault],
    lon: Array,
    lat: Array,
    poisson: float = 0.25,
) -> Displacement:
    """Sum the displacement of every subfault on a longitude-latitude grid.

    `lon` and `lat` are the grid's axes. The result has shape
    (len(lat), len(lon)).
    """
    lon_grid, lat_grid = np.meshgrid(
        np.asarray(lon, dtype=np.float64), np.asarray(lat, dtype=np.float64)
    )
    east = np.zeros_like(lon_grid)
    north = np.zeros_like(lon_grid)
    up = np.zeros_like(lon_grid)
    for subfault in subfaults:
        dx, dy = offsets(lon_grid, lat_grid, subfault.lon, subfault.lat)
        displacement = okada(subfault, dx, dy, poisson)
        east += displacement.east
        north += displacement.north
        up += displacement.up
    return Displacement(east=east, north=north, up=up)


# numpy's error model: a division by zero at an exact singular point gives an
# infinity, as the guards above expect, instead of raising.
@numba.njit(cache=True, error_model="numpy")
def _displace(
    east: Array,
    north: Array,
    ss: float,
    cs: float,
    sd: float,
    cd: float,
    length: float,
    width: float,
    depth: float,
    mu_ratio: float,
    strike_slip: float,
    dip_slip: float,
    tensile: float,
    out: Array,
) -> None:
    # out[:, k] is the east, north and up displacement at point k. The
    # weights are each dislocation's amount over 2 pi, signed as in (25)-(27).
    weights = (strike_slip, dip_slip, tensile)
    bottom = depth + 0.5 * width * sd
    for k in range(east.size):
        x = east[k] * ss + north[k] * cs + 0.5 * length
        y = -east[k] * cs + north[k] * ss + 0.5 * width * cd
        p = y * cd + bottom * sd
        q = y * sd - bottom * cd
        # Chinnery's notation: f(x, p) - f(x, p - W) - f(x - L, p) + f(x - L, p - W).
        ux0, uy0, uz0 = _corner(x, p, q, sd, cd, mu_ratio, weights)
        ux1, uy1, uz1 = _corner(x, p - width, q, sd, cd, mu_ratio, weights)
        ux2, uy2, uz2 = _corner(x - length, p, q, sd, cd, mu_ratio, weights)
        ux3, uy3, uz3 = _corner(x - length, p - width, q, sd, cd, mu_ratio, weights)
        ux = ux0 - ux1 - ux2 + ux3
        uy = uy0 - uy1 - uy2 + uy3
        out[0, k] = ux * ss - uy * cs
        out[1, k] = ux * cs + uy * ss
        out[2, k] = uz0 - uz1 - uz2 + uz3


@numba.njit(cache=True, error_model="numpy")
def _corner(
    xi: float,
    eta: float,
    q: float,
    sd: float,
    cd: float,
    mu_ratio: float,
    weights: tuple[float, float, float],
) -> tuple[float, float, float]:
    # Okada's strike-slip, dip-slip and tensile terms at one corner, weighted
    # and summed. mu_ratio is mu/(lambda+mu), which equals 1 - 2 nu.
    r = math.sqrt(xi * xi + eta * eta + q * q)
    x = math.sqrt(xi * xi + q * q)
    y_tilde = eta * cd + q * sd
    d_tilde = eta * sd - q * cd

    if abs(r + eta) < _EPS:
        log_re = -math.log(r - eta)
        inv_re = 0.0
    else:
        log_re = math.log(r + eta)
        inv_re = 1.0 / (r + eta)
    inv_rx = 0.0 if abs(r + xi) < _EPS else 1.0 / (r + xi)
    theta = 0.0 if abs(q) < _EPS else math.atan(xi * eta / (q * r))
    rd = r + d_tilde

    if cd > _COS_EPS:
        if abs(xi) < _EPS:
            i5 = 0.0
        else:
            i5 = (
                mu_ratio
                * 2.0
                / cd
                * math.atan(
                    (eta * (x + q * cd) + x * (r + x) * sd) / (xi * (r + x) * cd)
                )
            )
        i4 = mu_ratio / cd * (math.log(rd) - sd * log_re)
        i3 = mu_ratio * (y_tilde / (cd * rd) - log_re) + sd / cd * i4
        i1 = mu_ratio * (-xi / (cd * rd)) - sd / cd * i5
    else:
        i1 = -0.5 * mu_ratio * xi * q / rd**2
        i3 = 0.5 * mu_ratio * (eta / rd + y_tilde * q / rd**2 - log_re)
        i4 = -mu_ratio * q / rd
        i5 = -mu_ratio * xi * sd / rd
    i2 = -mu_ratio * log_re - i3

    rre = inv_re / r
    rrx = inv_rx / r
    strike_slip, dip_slip, tensile = weights
    ux = strike_slip * (xi * q * rre + theta + i1 * sd) + dip_slip * (
        q / r - i3 * sd * cd
    )
    uy = strike_slip * (y_tilde * q * rre + q * cd * inv_re + i2 * sd) + dip_slip * (
        y_tilde * q * rrx + cd * theta - i1 * sd * cd
    )
    uz = strike_slip * (d_tilde * q * rre + q * sd * inv_re + i4 * sd) + dip_slip * (
        d_tilde * q * rrx + sd * theta - i5 * sd * cd
    )
    if tensile != 0.0:
        shear = xi * q * rre - theta
        ux += tensile * (q * q * rre - i3 * sd * sd)
        uy += tensile * (-d_tilde * q * rrx - sd * shear - i1 * sd * sd)
        uz += tensile * (y_tilde * q * rrx + cd * shear - i5 * sd * sd)
    return ux, uy, uz
