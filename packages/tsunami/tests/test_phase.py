import math

import numpy as np
import pytest

from tsunami.phase import SOUND_SPEED, delay, speed_ratio
from tsunami.propagation import GRAVITY


def test_a_compressed_ocean_on_a_rigid_floor_is_slower_by_0_44_percent() -> None:
    # Watada (2013): compressibility and the stratification it brings slow a
    # tsunami over a 4 km ocean by 0.44%, whatever its period.
    ratio = speed_ratio(np.array([300.0, 1800.0, 7200.0]), 4000.0, elastic=False)
    np.testing.assert_allclose(1.0 - ratio, 0.0044, atol=5e-5)


def test_the_elastic_floor_slows_long_periods_as_abdolali_et_al_report() -> None:
    # Abdolali et al. (2019), a 6 km ocean: the floor's elasticity is
    # negligible below 5 minutes, overtakes compressibility (g h / 2 a^2)
    # near an hour, and slows a 180-minute wave by up to 4%.
    periods = np.array([5.0, 30.0, 120.0, 180.0]) * 60
    elastic = speed_ratio(periods, 6000.0) / speed_ratio(periods, 6000.0, elastic=False)
    slowdown = 1.0 - elastic
    compressibility = GRAVITY * 6000.0 / (2 * SOUND_SPEED**2)

    assert slowdown[0] < 0.002
    assert slowdown[1] < compressibility < slowdown[2]
    assert 0.02 < slowdown[3] < 0.04


def test_delay_moves_each_period_by_the_time_it_loses_over_the_path() -> None:
    # Two wave packets of 10 and 60 minutes, recorded after 8 hours of
    # travel over 4 km of ocean. The carrier of each comes later by
    # travel (1 / ratio - 1) for its own period, under half that period, so
    # its phase gives the delay without a wrap.
    time = np.arange(0.0, 16 * 3600.0, 30.0)
    travel = 8 * 3600.0
    series = np.zeros_like(time)
    packets = ((600.0, 4 * 3600.0, 1800.0), (3600.0, 10 * 3600.0, 3 * 3600.0))
    for period, centre, width in packets:
        envelope = np.exp(-(((time - centre) / width) ** 2))
        series += envelope * np.cos(2 * math.pi * (time - centre) / period)

    corrected = delay(time, series, travel, 4000.0)

    for period, centre, width in packets:
        near = np.abs(time - centre) < 1.5 * width
        carrier = np.exp(-2j * math.pi * time[near] / period)
        before = np.sum(series[near] * carrier)
        after = np.sum(corrected[near] * carrier)
        measured = np.angle(before / after) * period / (2 * math.pi)
        expected = travel * (1.0 / float(speed_ratio(period, 4000.0)) - 1.0)
        assert measured == pytest.approx(expected, rel=0.05)
        assert expected > 100.0


def test_an_uneven_record_or_a_mismatched_series_is_refused() -> None:
    time = np.array([0.0, 60.0, 180.0])
    with pytest.raises(ValueError, match="uniform"):
        delay(time, np.zeros(3), 3600.0, 4000.0)
    with pytest.raises(ValueError, match="shape"):
        delay(np.arange(3.0), np.zeros(4), 3600.0, 4000.0)
