"""Surface displacement of rectangular dislocations (Okada 1985).

Okada, Y. (1985). Surface deformation due to shear and tensile faults in a
half-space. Bull. Seismol. Soc. Am., 75(4), 1135-1154. Equations (25)-(30)
give the displacements; the frame below is his: x along strike, y normal to
it with the fault rising toward +y, the origin above the lower edge's end where
the strike starts.
"""

import math
from collections.abc import Iterable
from dataclasses import dataclass

import numpy as np

from tsunami.source.geo import Array, offsets
from tsunami.source.subfault import Subfault

# Guards for the removable singularities Okada lists in his section 4, in
# metres; cos(dip) below _COS_EPS uses the vertical-fault limits of (29).
_EPS = 1e-6
_COS_EPS = 1e-6

type Components = tuple[Array, Array, Array]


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
    centre; its `lon` and `lat` are not used.
    """
    strike = math.radians(subfault.strike)
    dip = math.radians(subfault.dip)
    sd, cd = math.sin(dip), math.cos(dip)
    length, width = subfault.length, subfault.width

    along = east * math.sin(strike) + north * math.cos(strike)
    across = -east * math.cos(strike) + north * math.sin(strike)
    x = along + 0.5 * length
    y = across + 0.5 * width * cd
    bottom = subfault.depth + 0.5 * width * sd
    p = y * cd + bottom * sd
    q = y * sd - bottom * cd

    mu_ratio = 1.0 - 2.0 * poisson
    corners = (
        (1.0, _kernels(x, p, q, sd, cd, mu_ratio)),
        (-1.0, _kernels(x, p - width, q, sd, cd, mu_ratio)),
        (-1.0, _kernels(x - length, p, q, sd, cd, mu_ratio)),
        (1.0, _kernels(x - length, p - width, q, sd, cd, mu_ratio)),
    )
    rake = math.radians(subfault.rake)
    weights = (
        -subfault.slip * math.cos(rake) / (2 * math.pi),
        -subfault.slip * math.sin(rake) / (2 * math.pi),
        subfault.opening / (2 * math.pi),
    )
    ux = np.zeros_like(x)
    uy = np.zeros_like(x)
    uz = np.zeros_like(x)
    for sign, kernels in corners:
        for weight, (kx, ky, kz) in zip(weights, kernels, strict=True):
            ux += sign * weight * kx
            uy += sign * weight * ky
            uz += sign * weight * kz

    return Displacement(
        east=ux * math.sin(strike) - uy * math.cos(strike),
        north=ux * math.cos(strike) + uy * math.sin(strike),
        up=uz,
    )


def deformation(
    subfaults: Iterable[Subfault],
    lon: Array,
    lat: Array,
    poisson: float = 0.25,
) -> Displacement:
    """Sum the displacement of every subfault on a longitude-latitude grid.

    `lon` and `lat` are the grid's axes; the result has shape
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


def _kernels(
    xi: Array, eta: Array, q: Array, sd: float, cd: float, mu_ratio: float
) -> tuple[Components, Components, Components]:
    """Okada's strike-slip, dip-slip and tensile terms at one corner.

    `mu_ratio` is mu/(lambda+mu), which equals 1 - 2 nu.
    """
    r = np.sqrt(xi * xi + eta * eta + q * q)
    x = np.sqrt(xi * xi + q * q)
    y_tilde = eta * cd + q * sd
    d_tilde = eta * sd - q * cd

    with np.errstate(divide="ignore", invalid="ignore"):
        eta_singular = np.abs(r + eta) < _EPS
        log_re = np.where(eta_singular, -np.log(r - eta), np.log(r + eta))
        inv_re = np.where(eta_singular, 0.0, 1.0 / (r + eta))
        inv_rx = np.where(np.abs(r + xi) < _EPS, 0.0, 1.0 / (r + xi))
        theta = np.where(np.abs(q) < _EPS, 0.0, np.arctan(xi * eta / (q * r)))
        rd = r + d_tilde

        if cd > _COS_EPS:
            i5 = np.where(
                np.abs(xi) < _EPS,
                0.0,
                mu_ratio
                * 2.0
                / cd
                * np.arctan(
                    (eta * (x + q * cd) + x * (r + x) * sd) / (xi * (r + x) * cd)
                ),
            )
            i4 = mu_ratio / cd * (np.log(rd) - sd * log_re)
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
        shear = xi * q * rre - theta

    strike_slip = (
        xi * q * rre + theta + i1 * sd,
        y_tilde * q * rre + q * cd * inv_re + i2 * sd,
        d_tilde * q * rre + q * sd * inv_re + i4 * sd,
    )
    dip_slip = (
        q / r - i3 * sd * cd,
        y_tilde * q * rrx + cd * theta - i1 * sd * cd,
        d_tilde * q * rrx + sd * theta - i5 * sd * cd,
    )
    tensile = (
        q * q * rre - i3 * sd * sd,
        -d_tilde * q * rrx - sd * shear - i1 * sd * sd,
        y_tilde * q * rrx + cd * shear - i5 * sd * sd,
    )
    return strike_slip, dip_slip, tensile
