"""Time- and space-dependent rupture occurrence (Davila et al. 2025, sec. 3.1.1).

Each section's time between ruptures follows a Brownian passage time (BPT)
distribution, so its chance of rupturing in a year grows with the years
since its last rupture. Sections rupture together through a Gaussian copula
whose correlation falls with the distance between them.
"""

import math
from dataclasses import dataclass
from statistics import NormalDist

import numpy as np
import numpy.typing as npt

from tsunami.hazard.zone import SECTIONS

Ints = npt.NDArray[np.int64]

# Their Table 1, sections 1 to 8 from the south: years since the last
# rupture in 2024, mean recurrence in years and aperiodicity.
ELAPSED = (17, 17, 50, 50, 50, 58, 58, 58)
RECURRENCE = (172.0, 172.0, 129.0, 78.0, 78.0, 110.0, 144.0, 96.0)
APERIODICITY = (0.70, 0.70, 0.59, 0.50, 0.45, 0.70, 0.62, 0.70)

# Distance in km over which the copula's correlation falls by e (their eq. 4,
# calibrated to the historical moment release), and between section centres.
GAMMA = 400.0
SPACING = 80.0

_NORMAL = NormalDist()


def bpt_cdf(t: float, mean: float, alpha: float) -> float:
    """Probability that a BPT interval is at most t years (their eq. 3)."""
    if t <= 0:
        return 0.0
    u1 = (math.sqrt(t / mean) - math.sqrt(mean / t)) / alpha
    u2 = (math.sqrt(t / mean) + math.sqrt(mean / t)) / alpha
    return _NORMAL.cdf(u1) + math.exp(2 / alpha**2) * _NORMAL.cdf(-u2)


def yearly(elapsed: int, mean: float, alpha: float) -> float:
    """Probability of a rupture in the year that brings the gap to `elapsed`.

    Their eq. 2: the BPT interval ends in this year given it outlasted the
    last one.
    """
    before = bpt_cdf(elapsed - 1, mean, alpha)
    return (bpt_cdf(elapsed, mean, alpha) - before) / (1.0 - before)


@dataclass(frozen=True)
class Ruptures:
    """Sections first to last (0 is the southern end) ruptured in one year.

    One entry per rupture, ordered by run within year within chunk of runs.
    """

    run: Ints
    year: Ints
    first: Ints
    last: Ints

    def __len__(self) -> int:
        return self.run.size


def simulate(
    rng: np.random.Generator,
    runs: int,
    years: int = 50,
    *,
    gamma: float = GAMMA,
    chunk: int = 100_000,
) -> Ruptures:
    """Return every rupture in `runs` catalogues of `years` from 2024.

    Each year, a section ruptures when the normal CDF of its correlated
    normal draw falls under its yearly probability (their eq. 5). Its gap
    then restarts at 1, and the others grow by one. Neighbouring sections that
    rupture in one year make one rupture.
    """
    elapsed_max = max(ELAPSED) + years + 1
    # Rupture when the normal draw itself is under the probability's quantile.
    threshold = np.array(
        [
            [
                _quantile(yearly(e, mean, alpha)) if e > 0 else -np.inf
                for e in range(elapsed_max)
            ]
            for mean, alpha in zip(RECURRENCE, APERIODICITY, strict=True)
        ]
    )
    centre = SPACING * np.arange(SECTIONS)
    covariance = np.exp(-(((centre[:, None] - centre[None, :]) / gamma) ** 2))
    factor = np.linalg.cholesky(covariance)
    section = np.arange(SECTIONS)

    columns: tuple[list[Ints], ...] = ([], [], [], [])
    for start in range(0, runs, chunk):
        count = min(chunk, runs - start)
        elapsed = np.tile(np.array(ELAPSED), (count, 1))
        for year in range(years):
            z = rng.standard_normal((count, SECTIONS)) @ factor.T
            broken = z < threshold[section, elapsed]
            run, first, last = _blocks(broken)
            for column, part in zip(
                columns,
                (run + start, np.full_like(run, year), first, last),
                strict=True,
            ):
                column.append(part)
            elapsed = np.where(broken, 1, elapsed + 1)
    run, when, first, last = (np.concatenate(column) for column in columns)
    return Ruptures(run=run, year=when, first=first, last=last)


def _blocks(broken: npt.NDArray[np.bool_]) -> tuple[Ints, Ints, Ints]:
    """Return the row, first and last section of each block of neighbours."""
    edges = np.zeros((broken.shape[0], broken.shape[1] + 2), dtype=np.int8)
    edges[:, 1:-1] = broken
    change = np.diff(edges, axis=1)
    # Row-major order pairs each block's rise with its fall.
    run, first = np.nonzero(change == 1)
    _, stop = np.nonzero(change == -1)
    return run.astype(np.int64), first.astype(np.int64), stop.astype(np.int64) - 1


def _quantile(p: float) -> float:
    if p <= 0.0:
        return -math.inf
    if p >= 1.0:
        return math.inf
    return _NORMAL.inv_cdf(p)
