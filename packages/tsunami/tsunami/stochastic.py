"""Random slip on a fault by Karhunen-Loève expansion (LeVeque et al. 2016).

LeVeque, R. J., Waagan, K., González, F. I., Rim, D. and Lin, G. (2016).
Generating random earthquake events for probabilistic tsunami hazard
assessment. Pure Appl. Geophys., 173, 3671-3692.

Slip is lognormal: its logarithm is a Gaussian field whose correlation
falls off with distance along strike and down dip. The expansion writes that
field in the eigenvectors of its covariance matrix, so a slip model is a few
independent standard normal numbers, the largest scales first.
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from tsunami.source.geo import Array, offsets
from tsunami.source.scaling import RIGIDITY
from tsunami.source.subfault import Subfault

# The paper's coefficient of variation of slip.
ALPHA = 0.5

# Correlation lengths as fractions of the rupture's length and width, after
# Mai and Beroza (2002), as the paper takes them.
CORRELATION = 0.4

# How fast slip falls to zero at the deep edge (the paper's eq. 4).
TAPER = 20.0


@dataclass(frozen=True)
class KarhunenLoeve:
    """The expansion of log-slip on a list of subfaults.

    values are the covariance eigenvalues from the largest down and modes the
    matching eigenvectors, one per column. The largest is left out: it is
    nearly uniform over the fault, and the moment fixes the mean slip anyway.
    taper is the factor that brings slip to zero at the deep edge.
    """

    faults: list[Subfault]
    values: Array
    modes: Array
    taper: Array

    def slip(self, z: Array, moment: float, rigidity: float = RIGIDITY) -> Array:
        """Return the slip per subfault for coefficients z of the first modes.

        The slip carries the given moment in N m. z = 0 gives the taper's
        shape alone.
        """
        terms = len(z)
        field = self.modes[:, :terms] @ (np.sqrt(self.values[:terms]) * z)
        shape = self.taper * np.exp(field)
        area = np.array([f.length * f.width for f in self.faults])
        scaled: Array = shape * moment / (rigidity * float(area @ shape))
        return scaled

    def sample(
        self,
        rng: np.random.Generator,
        moment: float,
        terms: int = 20,
        rigidity: float = RIGIDITY,
    ) -> Array:
        """Return one random slip model with the given moment."""
        return self.slip(
            rng.standard_normal(min(terms, self.values.size)), moment, rigidity
        )


def karhunen_loeve(
    faults: Sequence[Subfault],
    length: float,
    width: float,
    *,
    alpha: float = ALPHA,
    max_depth: float | None = None,
) -> KarhunenLoeve:
    """Return the expansion of log-slip over subfaults of one dipping plane.

    length and width are the rupture's, in metres. The correlation lengths
    are CORRELATION of each. alpha is the coefficient of variation of slip.
    max_depth, the depth where slip ends, defaults to the deepest edge.
    """
    faults = list(faults)
    along, down = _separations(faults)
    correlation = np.exp(-along / (CORRELATION * length) - down / (CORRELATION * width))
    # The Gaussian covariance that makes exp of the field lognormal with
    # coefficient of variation alpha and the correlation above (eq. 18).
    values, modes = np.linalg.eigh(np.log(alpha**2 * correlation + 1.0))
    order = np.argsort(values)[::-1][1:]
    depth = np.array([f.depth for f in faults])
    if max_depth is None:
        max_depth = max(
            f.depth + 0.5 * f.width * math.sin(math.radians(f.dip)) for f in faults
        )
    taper = 1.0 - np.exp(-TAPER * np.abs(depth - max_depth) / max_depth)
    return KarhunenLoeve(
        faults=faults,
        values=np.maximum(values[order], 0.0),
        modes=modes[:, order],
        taper=taper,
    )


def _separations(faults: list[Subfault]) -> tuple[Array, Array]:
    """Distances between subfault centres along strike and down dip (eq. 20).

    The down-dip distance is measured along the fault, so a fault whose dip
    steepens with depth, as a slab or a USGS finite fault does, counts each
    stretch at its own dip. The rest of the distance between centres lies
    along strike.
    """
    lon = np.array([f.lon for f in faults])
    lat = np.array([f.lat for f in faults])
    depth = np.array([f.depth for f in faults])
    position = _down_dip(depth, np.radians([f.dip for f in faults]))
    east, north = offsets(lon, lat, float(lon[0]), float(lat[0]))
    total = np.sqrt(
        (east[:, None] - east[None, :]) ** 2
        + (north[:, None] - north[None, :]) ** 2
        + (depth[:, None] - depth[None, :]) ** 2
    )
    down = np.abs(position[:, None] - position[None, :])
    along = np.sqrt(np.maximum(total**2 - down**2, 0.0))
    return along, down


def _down_dip(depth: Array, dip: Array) -> Array:
    """Each centre's distance down the fault from the shallowest one.

    Between consecutive depths the fault rises at the mean of their dips.
    """
    order = np.argsort(depth, kind="stable")
    rise = np.diff(depth[order])
    slope = np.sin(0.5 * (dip[order][1:] + dip[order][:-1]))
    position = np.empty_like(depth)
    position[order] = np.concatenate([[0.0], np.cumsum(rise / slope)])
    return position
