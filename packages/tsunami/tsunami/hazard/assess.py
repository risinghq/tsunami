"""Peak heights per rupture scenario, and how often they are exceeded."""

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
import numpy.typing as npt

from tsunami.greens import Greens
from tsunami.hazard.occurrence import Rupture
from tsunami.hazard.zone import SIZES, Scenario
from tsunami.source.geo import Array
from tsunami.source.scaling import RIGIDITY
from tsunami.source.subfault import Subfault
from tsunami.stochastic import karhunen_loeve


@dataclass(frozen=True)
class Peaks:
    """The highest sea surface each scenario raises at each gauge.

    uniform and its time have shape (scenarios, gauges); stochastic has
    shape (scenarios, realizations, gauges), one Karhunen-Loève slip per
    realization with the uniform slip's moment.
    """

    uniform: Array
    time: Array
    stochastic: Array


def scenario_peaks(
    greens: Greens,
    faults: Sequence[Subfault],
    scenarios: Sequence[Scenario],
    rng: np.random.Generator,
    *,
    realizations: int = 100,
    terms: int = 20,
) -> Peaks:
    """Return each scenario's peaks under uniform and Karhunen-Loève slip."""
    uniform, time, stochastic = [], [], []
    for scenario in scenarios:
        cells = scenario.cells
        heights = greens.heights[:, :, cells]
        size = scenario.size
        records = heights.sum(axis=-1) * size.slip
        uniform.append(records.max(axis=0))
        time.append(greens.time[records.argmax(axis=0)])
        expansion = karhunen_loeve([faults[i] for i in cells], size.length, size.width)
        moment = RIGIDITY * size.length * size.width * size.slip
        slips = np.array(
            [expansion.sample(rng, moment, terms) for _ in range(realizations)]
        )
        stochastic.append(np.einsum("tgn,rn->rtg", heights, slips).max(axis=1))
    return Peaks(np.array(uniform), np.array(time), np.array(stochastic))


@dataclass(frozen=True)
class Exceedance:
    """Probabilities that a gauge's peak reaches each threshold.

    Arrays have shape (thresholds, gauges). `per_rupture` is Davila et al.'s
    eq. 11: the chance for one rupture drawn from the simulated mix.
    `in_window` is the chance that some rupture in the window reaches it.
    """

    per_rupture: Array
    in_window: Array


@dataclass(frozen=True)
class Hazard:
    """The rupture statistics of the catalogues and their exceedance."""

    runs: int
    ruptures: int
    # Share of all ruptures, and chance of at least one per window, for each
    # Table 2 size from one section to eight.
    share: Array
    at_least_one: Array
    uniform: Exceedance
    stochastic: Exceedance


def assess(
    peaks: Peaks,
    scenarios: Sequence[Scenario],
    ruptures: Sequence[Rupture],
    runs: int,
    thresholds: Array,
    rng: np.random.Generator,
) -> Hazard:
    """Return the exceedance of the thresholds over simulated catalogues.

    Each rupture takes one of its scenarios down dip at random, each equally
    likely, and for the stochastic peaks one of its slip realizations.
    """
    first = np.array([r.first for r in ruptures], dtype=np.int64)
    sections = np.array([r.last - r.first + 1 for r in ruptures], dtype=np.int64)
    run = np.array([r.run for r in ruptures], dtype=np.int64)
    gauges = peaks.uniform.shape[1]
    realizations = peaks.stochastic.shape[1]

    share = np.bincount(sections - 1, minlength=len(SIZES)) / len(ruptures)
    at_least_one = np.zeros(len(SIZES))
    for k in range(len(SIZES)):
        at_least_one[k] = np.unique(run[sections == k + 1]).size / runs

    options: dict[tuple[int, int], list[int]] = {}
    for i, scenario in enumerate(scenarios):
        options.setdefault((scenario.size.sections, scenario.first), []).append(i)
    chosen = np.empty(len(ruptures), dtype=np.int64)
    uniform_rate = np.zeros((thresholds.size, gauges))
    stochastic_rate = np.zeros((thresholds.size, gauges))
    for (k, start), indices in options.items():
        mine = np.flatnonzero((sections == k) & (first == start))
        if mine.size == 0:
            continue
        chosen[mine] = rng.choice(indices, size=mine.size)
        weight = mine.size / len(ruptures)
        uniform_rate += weight * _reaches(peaks.uniform[indices], thresholds)
        stochastic_rate += weight * _reaches(
            peaks.stochastic[indices].reshape(-1, gauges), thresholds
        )

    draw = rng.integers(realizations, size=len(ruptures))
    return Hazard(
        runs=runs,
        ruptures=len(ruptures),
        share=share,
        at_least_one=at_least_one,
        uniform=Exceedance(
            uniform_rate,
            _window(run, peaks.uniform[chosen], runs, thresholds),
        ),
        stochastic=Exceedance(
            stochastic_rate,
            _window(run, peaks.stochastic[chosen, draw], runs, thresholds),
        ),
    )


def _reaches(peaks: Array, thresholds: Array) -> Array:
    """Share of rows of (n, gauges) peaks at or above each threshold."""
    reached: Array = (peaks[None, :, :] >= thresholds[:, None, None]).mean(axis=1)
    return reached


def _window(
    run: npt.NDArray[np.int64], peaks: Array, runs: int, thresholds: Array
) -> Array:
    """Share of runs whose highest peak reaches each threshold."""
    highest = np.zeros((runs, peaks.shape[1]))
    np.maximum.at(highest, run, peaks)
    return _reaches(highest, thresholds)
