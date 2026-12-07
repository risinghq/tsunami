"""The median and scatter of ground motion that an earthquake should cause.

The model is Zhao et al. (2006, doi:10.1785/0120050122), fitted to Japanese
records of crustal, interface and intraslab earthquakes: the three kinds Peru
has, in one functional form and one table. It predicts the geometric mean of
the two horizontal components, for PGA and 5 %-damped PSA from 0.05 to 5 s.

Zhao's distance is to the rupture. An event IGP reports has only a
hypocentre, so the distance is from it, which is close for M<7. For a larger
event it overstates the distance near the fault, and the stations correct
the map there.
"""

from dataclasses import dataclass
from typing import Literal

import numpy as np

from tsunami.source.geo import Array

type Regime = Literal["crustal", "interface", "slab"]

KM = 1000.0
CM = 0.01

# Table 4 and the within-event sigma of Table 5, p. 903. Period 0 is PGA.
# CH, C1, C2, C3 and C4 are the site terms of Table 2's classes, from hard
# rock to soft soil.
_BASE = np.array(
    [
        # period a      b         c       d      e        FR     CH      C1      C2      C3      C4      sigma
        [0.00, 1.101, -0.00564, 0.0055, 1.080, 0.01412, 0.251, 0.293, 1.111, 1.344, 1.355, 1.420, 0.604],
        [0.05, 1.076, -0.00671, 0.0075, 1.060, 0.01463, 0.251, 0.939, 1.684, 1.793, 1.747, 1.814, 0.640],
        [0.10, 1.118, -0.00787, 0.0090, 1.083, 0.01423, 0.240, 1.499, 2.061, 2.135, 2.031, 2.082, 0.694],
        [0.15, 1.134, -0.00722, 0.0100, 1.053, 0.01509, 0.251, 1.462, 1.916, 2.168, 2.052, 2.113, 0.702],
        [0.20, 1.147, -0.00659, 0.0120, 1.014, 0.01462, 0.260, 1.280, 1.669, 2.085, 2.001, 2.030, 0.692],
        [0.25, 1.149, -0.00590, 0.0140, 0.966, 0.01459, 0.269, 1.121, 1.468, 1.942, 1.941, 1.937, 0.682],
        [0.30, 1.163, -0.00520, 0.0150, 0.934, 0.01458, 0.259, 0.852, 1.172, 1.683, 1.808, 1.770, 0.670],
        [0.40, 1.200, -0.00422, 0.0100, 0.959, 0.01257, 0.248, 0.365, 0.655, 1.127, 1.482, 1.397, 0.659],
        [0.50, 1.250, -0.00338, 0.0060, 1.008, 0.01114, 0.247, -0.207, 0.071, 0.515, 0.934, 0.955, 0.653],
        [0.60, 1.293, -0.00282, 0.0030, 1.088, 0.01019, 0.233, -0.705, -0.429, -0.003, 0.394, 0.559, 0.653],
        [0.70, 1.336, -0.00258, 0.0025, 1.084, 0.00979, 0.220, -1.144, -0.866, -0.449, -0.111, 0.188, 0.652],
        [0.80, 1.386, -0.00242, 0.0022, 1.088, 0.00944, 0.232, -1.609, -1.325, -0.928, -0.620, -0.246, 0.647],
        [0.90, 1.433, -0.00232, 0.0020, 1.109, 0.00972, 0.220, -2.023, -1.732, -1.349, -1.066, -0.643, 0.653],
        [1.00, 1.479, -0.00220, 0.0020, 1.115, 0.01005, 0.211, -2.451, -2.152, -1.776, -1.523, -1.084, 0.657],
        [1.25, 1.551, -0.00207, 0.0020, 1.083, 0.01003, 0.251, -3.243, -2.923, -2.542, -2.327, -1.936, 0.660],
        [1.50, 1.621, -0.00224, 0.0020, 1.091, 0.00928, 0.248, -3.888, -3.548, -3.169, -2.979, -2.661, 0.664],
        [2.00, 1.694, -0.00201, 0.0025, 1.055, 0.00833, 0.263, -4.783, -4.410, -4.039, -3.871, -3.640, 0.669],
        [2.50, 1.748, -0.00187, 0.0028, 1.052, 0.00776, 0.262, -5.444, -5.049, -4.698, -4.496, -4.341, 0.671],
        [3.00, 1.759, -0.00147, 0.0032, 1.025, 0.00644, 0.307, -5.839, -5.431, -5.089, -4.893, -4.758, 0.667],
        [4.00, 1.826, -0.00195, 0.0040, 1.044, 0.00590, 0.353, -6.598, -6.181, -5.882, -5.698, -5.588, 0.647],
        [5.00, 1.825, -0.00237, 0.0050, 1.065, 0.00510, 0.248, -6.752, -6.347, -6.051, -5.873, -5.798, 0.643],
    ]
)  # fmt: skip

# Table 4's SI, SS and SSL, and Table 6's magnitude-squared terms and
# between-event sigmas, p. 907, in _BASE's period order.
_CRUSTAL = np.array(
    [
        # QC      WC      tauC
        [0.0, 0.0, 0.303], [0.0, 0.0, 0.326], [0.0, 0.0, 0.342],
        [0.0, 0.0, 0.331], [0.0, 0.0, 0.312], [0.0, 0.0, 0.298],
        [0.0, 0.0, 0.300], [0.0, 0.0, 0.346], [-0.0126, 0.0116, 0.338],
        [-0.0329, 0.0202, 0.349], [-0.0501, 0.0274, 0.351],
        [-0.0650, 0.0336, 0.356], [-0.0781, 0.0391, 0.348],
        [-0.0899, 0.0440, 0.338], [-0.1148, 0.0545, 0.313],
        [-0.1351, 0.0630, 0.306], [-0.1672, 0.0764, 0.283],
        [-0.1921, 0.0869, 0.287], [-0.2124, 0.0954, 0.278],
        [-0.2445, 0.1088, 0.273], [-0.2694, 0.1193, 0.275],
    ]
)  # fmt: skip
_INTERFACE = np.array(
    [
        # SI      QI       WI      tauI
        [0.000, 0.0, 0.0, 0.308], [0.000, 0.0, 0.0, 0.343],
        [0.000, 0.0, 0.0, 0.403], [0.000, -0.0138, 0.0286, 0.367],
        [0.000, -0.0256, 0.0352, 0.328], [0.000, -0.0348, 0.0403, 0.289],
        [0.000, -0.0423, 0.0445, 0.280], [-0.041, -0.0541, 0.0511, 0.271],
        [-0.053, -0.0632, 0.0562, 0.277], [-0.103, -0.0707, 0.0604, 0.296],
        [-0.146, -0.0771, 0.0639, 0.313], [-0.164, -0.0825, 0.0670, 0.329],
        [-0.206, -0.0874, 0.0697, 0.324], [-0.239, -0.0917, 0.0721, 0.328],
        [-0.256, -0.1009, 0.0772, 0.339], [-0.306, -0.1083, 0.0814, 0.352],
        [-0.321, -0.1202, 0.0880, 0.360], [-0.337, -0.1293, 0.0931, 0.356],
        [-0.331, -0.1368, 0.0972, 0.338], [-0.390, -0.1486, 0.1038, 0.307],
        [-0.498, -0.1578, 0.1090, 0.272],
    ]
)  # fmt: skip
_SLAB = np.array(
    [
        # SS     SSL     PS      QS       WS      tauS
        [2.607, -0.528, 0.1392, 0.1584, -0.0529, 0.321],
        [2.764, -0.551, 0.1636, 0.1932, -0.0841, 0.378],
        [2.156, -0.420, 0.1690, 0.2057, -0.0877, 0.420],
        [2.161, -0.431, 0.1669, 0.1984, -0.0773, 0.372],
        [1.901, -0.372, 0.1631, 0.1856, -0.0644, 0.324],
        [1.814, -0.360, 0.1588, 0.1714, -0.0515, 0.294],
        [2.181, -0.450, 0.1544, 0.1573, -0.0395, 0.284],
        [2.432, -0.506, 0.1460, 0.1309, -0.0183, 0.278],
        [2.629, -0.554, 0.1381, 0.1078, -0.0008, 0.272],
        [2.702, -0.575, 0.1307, 0.0878, 0.0136, 0.285],
        [2.654, -0.572, 0.1239, 0.0705, 0.0254, 0.290],
        [2.480, -0.540, 0.1176, 0.0556, 0.0352, 0.299],
        [2.332, -0.522, 0.1116, 0.0426, 0.0432, 0.289],
        [2.233, -0.509, 0.1060, 0.0314, 0.0498, 0.286],
        [2.029, -0.469, 0.0933, 0.0093, 0.0612, 0.277],
        [1.589, -0.379, 0.0821, -0.0062, 0.0674, 0.282],
        [0.966, -0.248, 0.0628, -0.0235, 0.0692, 0.300],
        [0.789, -0.221, 0.0465, -0.0287, 0.0622, 0.292],
        [1.037, -0.263, 0.0322, -0.0261, 0.0496, 0.274],
        [0.561, -0.169, 0.0083, -0.0065, 0.0150, 0.281],
        [0.225, -0.120, -0.0117, 0.0246, -0.0268, 0.296],
    ]
)  # fmt: skip

PERIODS = _BASE[:, 0]
# The focal depth term starts at 15 km and stops growing at 125 km, p. 901.
DEPTH_START = 15.0
DEPTH_CAP = 125.0
# Table 2's site classes by Vs30 in m/s: hard rock, rock, hard, medium and
# soft soil.
SITE_LIMITS = (1100.0, 600.0, 300.0, 200.0)


@dataclass(frozen=True)
class Prediction:
    """The natural log of the median in m/s², and its sigmas in log units.

    `between` (tau) scatters every station of one event together; `within`
    (phi) scatters each station on its own.
    """

    median: Array
    between: float
    within: float

    @property
    def total(self) -> float:
        return float(np.hypot(self.between, self.within))


def zhao2006(
    period: float,
    regime: Regime,
    magnitude: float,
    depth: float,
    distance: Array,
    vs30: float,
    *,
    reverse: bool = False,
) -> Prediction:
    """Return Zhao's prediction at distances in metres from an event.

    period is in seconds, 0 for PGA, and must be one of PERIODS. depth is the
    hypocentre's in metres. reverse adds the crustal reverse-faulting term,
    which needs a mechanism IGP does not report.
    """
    row = _row(period)
    a, b, c, d, e, fr, *site, sigma = _BASE[row, 1:]
    r = np.asarray(distance, dtype=float) / KM
    h = min(depth / KM, DEPTH_CAP)
    ln = (
        a * magnitude
        + b * r
        - np.log(r + c * np.exp(d * magnitude))
        + (e * (h - DEPTH_START) if h >= DEPTH_START else 0.0)
        + _site(site, vs30)
    )
    if regime == "crustal":
        q, w, tau = _CRUSTAL[row]
        ln += fr * reverse + q * (magnitude - 6.3) ** 2 + w
    elif regime == "interface":
        si, q, w, tau = _INTERFACE[row]
        ln += si + q * (magnitude - 6.3) ** 2 + w
    else:
        ss, ssl, p, q, w, tau = _SLAB[row]
        ln += ss + ssl * np.log(r) + p * (magnitude - 6.5)
        ln += q * (magnitude - 6.5) ** 2 + w
    return Prediction(median=ln + np.log(CM), between=float(tau), within=float(sigma))


def _row(period: float) -> int:
    found = np.flatnonzero(np.isclose(PERIODS, period))
    if found.size == 0:
        raise ValueError(f"Zhao et al. (2006) has no period {period} s")
    return int(found[0])


def _site(terms: list[float], vs30: float) -> float:
    for limit, term in zip(SITE_LIMITS, terms, strict=False):
        if vs30 > limit:
            return term
    return terms[-1]
