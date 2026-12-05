"""Tide prediction from harmonic constants, and their fit to a sea-level record.

A constituent is a cosine whose phase is a sum of the astronomical arguments
named by its Doodson numbers. Its amplitude and phase drift over the 18.61-year
lunar nodal cycle by the factors f and u. The prediction at time t is the sum
of f H cos(V(t) + u(t) - g), where H and g are the constants of a place,
with g in degrees behind Greenwich. A fit and a prediction share the same
arguments, so constants fitted in one year predict another.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import numpy as np
import numpy.typing as npt

from tsunami.observations.series import Instants, Series
from tsunami.source.geo import Array

__all__ = [
    "CONSTITUENTS",
    "Constants",
    "Constituent",
    "Fit",
    "fit",
    "mean_high_water",
    "predict",
    "resolvable",
    "speed",
]

J2000 = np.datetime64("2000-01-01T12:00:00", "s")

# Doodson numbers on (tau, s, h, p, N', p1) and the phase added in quarter
# turns, as in Schureman (1958) and Pugh (1987, table 4.2). They are listed
# largest first at a typical Pacific gauge. M4 is the shallow-water overtide
# of M2.
CONSTITUENTS: dict[str, tuple[tuple[int, ...], int]] = {
    "M2": ((2, 0, 0, 0, 0, 0), 0),
    "K1": ((1, 1, 0, 0, 0, 0), 1),
    "S2": ((2, 2, -2, 0, 0, 0), 0),
    "O1": ((1, -1, 0, 0, 0, 0), -1),
    "N2": ((2, -1, 0, 1, 0, 0), 0),
    "P1": ((1, 1, -2, 0, 0, 0), -1),
    "K2": ((2, 2, 0, 0, 0, 0), 0),
    "Q1": ((1, -2, 0, 1, 0, 0), -1),
    "M4": ((4, 0, 0, 0, 0, 0), 0),
}

# Degrees at J2000 and degrees per Julian century of the mean longitudes of
# the moon (s), the sun (h), the lunar perigee (p), the ascending node (N) and
# the solar perigee (p1), after Meeus (1998, ch. 47) and Simon et al. (1994).
_S = (218.3164477, 481267.88123421)
_H = (280.46646, 36000.76983)
_P = (83.3532465, 4069.0137287)
_N = (125.04452, -1934.136261)
_P1 = (282.93735, 1.71946)

# Degrees per Julian century of the mean lunar time: one solar day turns the
# mean sun's hour angle by 360 degrees.
_TAU_RATE = 360.0 * 36525.0 + _H[1] - _S[1]


@dataclass(frozen=True)
class Constituent:
    """Amplitude in metres and phase lag behind Greenwich in degrees."""

    amplitude: float
    phase: float


type Constants = Mapping[str, Constituent]


def speed(name: str) -> float:
    """Return a constituent's speed in degrees per hour."""
    numbers, _ = CONSTITUENTS[name]
    rates = (_TAU_RATE, _S[1], _H[1], _P[1], -_N[1], _P1[1])
    return sum(n * r for n, r in zip(numbers, rates, strict=True)) / (36525 * 24)


def resolvable(span: float) -> list[str]:
    """Return the constituents a record of span seconds separates.

    Two constituents separate when their frequencies differ by at least one
    cycle over the record (the Rayleigh criterion). A constituent too close
    to a larger one already chosen is left out, and the larger one absorbs it.
    """
    chosen: list[str] = []
    for name in CONSTITUENTS:
        if all(abs(speed(name) - speed(c)) / 360 * span / 3600 >= 1 for c in chosen):
            chosen.append(name)
    return chosen


def _arguments(time: Instants) -> tuple[Array, ...]:
    """Return tau, s, h, p, N' and p1 in degrees at each instant."""
    centuries = (time - J2000) / np.timedelta64(1, "s") / (36525 * 86400)
    s, h, p, n, p1 = (a + b * centuries for a, b in (_S, _H, _P, _N, _P1))
    hours = (time - time.astype("datetime64[D]")) / np.timedelta64(1, "h")
    tau = 180.0 + 15.0 * hours + h - s
    return tau, s, h, p, -n, p1


def _nodal(name: str, node: Array) -> tuple[Array, Array]:
    """Return f and u in degrees for a constituent at the node's longitude N.

    The series are those of Pugh (1987, table 4.3) and Schureman (1958). S2
    and P1 are solar and do not drift; N2 drifts as M2 and Q1 as O1.
    """
    n = np.radians(node)
    match name:
        case "M2" | "N2":
            return 1.0004 - 0.0373 * np.cos(n) + 0.0002 * np.cos(2 * n), -2.14 * np.sin(
                n
            )
        case "M4":
            f, u = _nodal("M2", node)
            return f**2, 2 * u
        case "K1":
            f = (
                1.0060
                + 0.1150 * np.cos(n)
                - 0.0088 * np.cos(2 * n)
                + 0.0006 * np.cos(3 * n)
            )
            u = -8.86 * np.sin(n) + 0.68 * np.sin(2 * n) - 0.07 * np.sin(3 * n)
            return f, u
        case "O1" | "Q1":
            f = (
                1.0089
                + 0.1871 * np.cos(n)
                - 0.0147 * np.cos(2 * n)
                + 0.0014 * np.cos(3 * n)
            )
            u = 10.80 * np.sin(n) - 1.34 * np.sin(2 * n) + 0.19 * np.sin(3 * n)
            return f, u
        case "K2":
            f = (
                1.0241
                + 0.2863 * np.cos(n)
                + 0.0083 * np.cos(2 * n)
                - 0.0015 * np.cos(3 * n)
            )
            u = -17.74 * np.sin(n) + 0.68 * np.sin(2 * n) - 0.04 * np.sin(3 * n)
            return f, u
        case _:
            return np.ones_like(n), np.zeros_like(n)


def _basis(time: Instants, names: Sequence[str]) -> Array:
    """Return the columns f cos(V + u) and f sin(V + u) of each constituent."""
    arguments = _arguments(time)
    node = -arguments[4]
    columns = []
    for name in names:
        numbers, quarter = CONSTITUENTS[name]
        v = 90.0 * quarter + sum(k * a for k, a in zip(numbers, arguments, strict=True))
        f, u = _nodal(name, node)
        angle = np.radians(v + u)
        columns += [f * np.cos(angle), f * np.sin(angle)]
    return np.column_stack(columns)


def predict(constants: Constants, time: Instants) -> Array:
    """Return the tide in metres about mean sea level at each instant."""
    if not constants:
        return np.zeros(time.shape)
    names = list(constants)
    weights = []
    for name in names:
        c = constants[name]
        lag = np.radians(c.phase)
        weights += [c.amplitude * np.cos(lag), c.amplitude * np.sin(lag)]
    tide: Array = _basis(time, names) @ np.array(weights)
    return tide


@dataclass(frozen=True)
class Fit:
    """A record's mean, trend and tide.

    The trend is in metres per day about `middle`, the record's midpoint.
    """

    mean: float
    trend: float
    middle: np.datetime64
    constants: Constants

    def curve(self, time: Instants) -> Array:
        """Return the fitted sea level at each instant."""
        days = (time - self.middle) / np.timedelta64(1, "D")
        return self.mean + self.trend * days + predict(self.constants, time)


def fit(series: Series, keep: npt.NDArray[np.bool_] | None = None) -> Fit:
    """Fit a mean, a trend and the constituents the record separates.

    Only the samples where keep is true enter the fit; the default is all.
    """
    keep = np.ones(series.time.shape, dtype=bool) if keep is None else keep
    time = series.time[keep]
    span = float((time.max() - time.min()) / np.timedelta64(1, "s"))
    names = resolvable(span)
    middle = time.min() + (time.max() - time.min()) // 2
    days = (time - middle) / np.timedelta64(1, "D")
    design = np.column_stack([np.ones(days.shape), days, _basis(time, names)])
    solution, *_ = np.linalg.lstsq(design, series.height[keep], rcond=None)
    constants = {
        name: Constituent(
            amplitude=float(np.hypot(*solution[2 + 2 * i : 4 + 2 * i])),
            phase=float(
                np.degrees(np.arctan2(solution[3 + 2 * i], solution[2 + 2 * i])) % 360
            ),
        )
        for i, name in enumerate(names)
    }
    return Fit(float(solution[0]), float(solution[1]), middle, constants)


def mean_high_water(constants: Constants, start: np.datetime64 = J2000) -> float:
    """Return the mean height of the high waters over one nodal cycle.

    The tide is sampled every ten minutes for 18.61 years from start; a high
    water is a sample above both neighbours and above mean sea level.
    """
    step = np.timedelta64(600, "s")
    count = int(18.61 * 365.25 * 144)
    time = start.astype("datetime64[s]") + step * np.arange(count)
    tide = predict(constants, time)
    middle = tide[1:-1]
    high = (middle > tide[:-2]) & (middle >= tide[2:]) & (middle > 0)
    return float(middle[high].mean())
