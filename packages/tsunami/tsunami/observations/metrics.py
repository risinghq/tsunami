"""Compare a modelled waveform with an observed one."""

from dataclasses import dataclass

import numpy as np

from tsunami.source.geo import Array


@dataclass(frozen=True)
class Comparison:
    """How a model's waveform at one gauge matches the observed one.

    Times are seconds on the inputs' common axis; NaN where the wave never
    passed the threshold. `lag` is positive when the model arrives late, and
    `correlation` and `rms` compare the waveforms after the model is shifted
    by `lag`.
    """

    arrival_observed: float
    arrival_model: float
    peak_observed: float
    peak_model: float
    lag: float
    correlation: float
    rms: float


def compare(
    t_obs: Array,
    h_obs: Array,
    t_model: Array,
    h_model: Array,
    start: float,
    end: float,
    step: float = 15.0,
    threshold: float = 0.01,
    max_lag: float = 600.0,
) -> Comparison:
    """Compare the two waveforms from start to end, on a step-second grid.

    Both series are interpolated linearly onto the grid, so they may be
    sampled at different times. The lag is the shift within max_lag that
    best correlates them; arrival is the first time |h| passes threshold
    metres and peak the largest |h|, with its sign.
    """
    grid = np.arange(start, end + step / 2, step)
    obs = np.interp(grid, t_obs, h_obs)
    model = np.interp(grid, t_model, h_model)
    shift = _best_shift(obs, model, int(max_lag // step))
    a, b = _overlap(obs, model, shift)
    return Comparison(
        arrival_observed=_arrival(grid, obs, threshold),
        arrival_model=_arrival(grid, model, threshold),
        peak_observed=_peak(obs),
        peak_model=_peak(model),
        lag=shift * step,
        correlation=float(np.corrcoef(a, b)[0, 1]),
        rms=float(np.sqrt(np.mean((a - b) ** 2))),
    )


def _overlap(obs: Array, model: Array, shift: int) -> tuple[Array, Array]:
    # A model late by shift samples matches obs[i] with model[i + shift].
    if shift >= 0:
        return obs[: obs.size - shift], model[shift:]
    return obs[-shift:], model[: model.size + shift]


def _best_shift(obs: Array, model: Array, most: int) -> int:
    shifts = range(-most, most + 1)
    scores = [np.corrcoef(*_overlap(obs, model, s))[0, 1] for s in shifts]
    return shifts[int(np.nanargmax(scores))]


def _arrival(grid: Array, h: Array, threshold: float) -> float:
    above = np.flatnonzero(np.abs(h) > threshold)
    return float(grid[above[0]]) if above.size else float("nan")


def _peak(h: Array) -> float:
    return float(h[np.argmax(np.abs(h))])
