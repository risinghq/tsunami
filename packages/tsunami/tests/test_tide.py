import numpy as np
import pytest

from tsunami.observations import Series, utc
from tsunami.tide import Constituent, fit, mean_high_water, predict, resolvable, speed

PACIFIC = {
    "M2": Constituent(0.45, 265.0),
    "K1": Constituent(0.12, 218.0),
    "S2": Constituent(0.17, 305.0),
    "O1": Constituent(0.05, 172.0),
    "N2": Constituent(0.10, 245.0),
    "P1": Constituent(0.04, 215.0),
    "K2": Constituent(0.05, 300.0),
    "Q1": Constituent(0.01, 140.0),
    "M4": Constituent(0.02, 150.0),
}


def _every(start: str, days: float, minutes: int = 10) -> np.ndarray:
    count = int(days * 1440 / minutes)
    return utc(start) + np.arange(count) * np.timedelta64(60 * minutes, "s")


@pytest.mark.parametrize(
    ("name", "degrees_per_hour"),
    [
        ("M2", 28.9841042),
        ("S2", 30.0),
        ("N2", 28.4397295),
        ("K2", 30.0821373),
        ("K1", 15.0410686),
        ("O1", 13.9430356),
        ("P1", 14.9589314),
        ("Q1", 13.3986609),
        ("M4", 57.9682084),
    ],
)
def test_speeds_match_the_published_ones(name: str, degrees_per_hour: float) -> None:
    assert speed(name) == pytest.approx(degrees_per_hour, abs=1e-6)


# UTide 0.4.0 (utide.reconstruct, nodal corrections on) for PACIFIC without M4,
# which UTide derives from M2 differently.
UTIDE_HEIGHTS = [
    ("2015-03-01T00:00", -0.4217),
    ("2015-03-01T07:00", 0.3858),
    ("2015-03-01T14:00", -0.2018),
    ("2015-03-01T21:00", 0.1002),
    ("2015-03-02T04:00", -0.1149),
    ("2015-03-02T11:00", 0.0402),
    ("2015-03-02T18:00", 0.2217),
    ("2015-03-03T01:00", -0.4781),
]


def test_predictions_match_utide_for_the_same_constants() -> None:
    constants = {name: c for name, c in PACIFIC.items() if name != "M4"}
    time = np.array([utc(at) for at, _ in UTIDE_HEIGHTS])
    expected = np.array([height for _, height in UTIDE_HEIGHTS])

    assert np.abs(predict(constants, time) - expected).max() < 0.005


def test_a_month_leaves_the_neighbours_of_k1_and_s2_to_them() -> None:
    assert resolvable(30 * 86400) == ["M2", "K1", "S2", "O1", "N2", "Q1", "M4"]
    assert resolvable(365 * 86400) == list(PACIFIC)


def test_constants_fitted_in_one_year_predict_another() -> None:
    # 2006 and 2015 sit near opposite ends of the nodal cycle, where K1's
    # amplitude factor moves from about 1.11 to 0.88. Constants that ignored
    # the drift would miss the second year by centimetres.
    time = _every("2006-01-01", 365, minutes=30)
    record = Series(time, 1.3 + predict(PACIFIC, time))

    fitted = fit(record)

    for name, truth in PACIFIC.items():
        assert fitted.constants[name].amplitude == pytest.approx(
            truth.amplitude, abs=1e-3
        )
        lag = (fitted.constants[name].phase - truth.phase + 180) % 360 - 180
        assert abs(lag) < 0.5
    later = _every("2015-01-01", 30)
    error = predict(fitted.constants, later) - predict(PACIFIC, later)
    assert np.abs(error).max() < 2e-3


def test_the_fit_skips_the_samples_left_out() -> None:
    time = _every("2025-03-01", 30, minutes=5)
    clean = 0.4 + predict(PACIFIC, time)
    spoilt = (time > utc("2025-03-10")) & (time < utc("2025-03-11"))
    height = clean + np.where(spoilt, 3.0, 0.0)

    fitted = fit(Series(time, height), keep=~spoilt)

    expected = fit(Series(time, clean)).curve(time)
    assert np.abs(fitted.curve(time) - expected).max() < 0.005


def test_mean_high_water_of_a_lone_m2_is_its_amplitude() -> None:
    assert mean_high_water({"M2": Constituent(0.5, 100.0)}) == pytest.approx(
        0.5, abs=0.002
    )


def test_mean_high_water_lies_between_m2_and_the_spring_tide() -> None:
    m2 = PACIFIC["M2"].amplitude
    assert m2 < mean_high_water(PACIFIC) < m2 + PACIFIC["S2"].amplitude + 0.2
