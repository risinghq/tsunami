import dataclasses
import itertools
import json
import math
from pathlib import Path

import numpy as np
import pytest

from tsunami.gauges import Placement
from tsunami.greens import Greens, geometry, write_greens
from tsunami.hazard.__main__ import PORTS, main
from tsunami.hazard.assess import Peaks, assess
from tsunami.hazard.occurrence import (
    APERIODICITY,
    ELAPSED,
    RECURRENCE,
    Ruptures,
    bpt_cdf,
    simulate,
    yearly,
)
from tsunami.hazard.zone import DOWN, SIZES, scenarios, zone


def test_every_size_slides_along_the_sections_and_down_dip() -> None:
    every = scenarios()

    # Their 36 ruptures, and 16 to 6 positions down dip for widths of 50 km
    # to 150 km over 200 km.
    counts = [sum(s.size == size for s in every) for size in SIZES]
    assert counts == [128, 98, 72, 55, 36, 24, 14, 6]
    assert len({(s.size, s.first) for s in every}) == 36
    faults = zone()
    assert len(faults) == 640
    for s in every:
        cells = s.cells
        assert cells.size == 4 * s.size.sections * s.size.rows
        rows = cells % DOWN
        assert rows.min() == s.row
        assert rows.max() == s.row + s.size.rows - 1
        along = cells // DOWN
        assert along.min() == 4 * s.first
        assert along.max() == 4 * s.last + 3


def test_the_bpt_distribution_matches_its_density() -> None:
    mean, alpha = 110.0, 0.7
    t = np.linspace(1e-3, 300.0, 300_001)
    density = np.sqrt(mean / (2 * math.pi * alpha**2 * t**3)) * np.exp(
        -((t - mean) ** 2) / (2 * mean * alpha**2 * t)
    )
    integral = np.concatenate(
        [[0.0], np.cumsum(0.5 * (density[1:] + density[:-1]) * np.diff(t))]
    )
    for years in (20.0, 58.0, 110.0, 250.0):
        index = int(np.searchsorted(t, years))
        assert bpt_cdf(years, mean, alpha) == pytest.approx(integral[index], abs=1e-4)
    assert bpt_cdf(0.0, mean, alpha) == 0.0
    assert bpt_cdf(1e5, mean, alpha) == pytest.approx(1.0)
    survived = 1.0 - bpt_cdf(57.0, mean, alpha)
    expected = (bpt_cdf(58.0, mean, alpha) - bpt_cdf(57.0, mean, alpha)) / survived
    assert yearly(58, mean, alpha) == pytest.approx(expected)


def test_catalogues_rupture_each_section_at_its_yearly_rate() -> None:
    runs = 20_000
    ruptures = simulate(np.random.default_rng(5), runs, years=3, gamma=1.0)

    assert ((ruptures.first >= 0) & (ruptures.last < 8)).all()
    assert (ruptures.first <= ruptures.last).all()
    assert ((ruptures.year >= 0) & (ruptures.year < 3)).all()
    by_year: dict[tuple[int, int], list[tuple[int, int]]] = {}
    for run, year, first, last in zip(
        ruptures.run.tolist(),
        ruptures.year.tolist(),
        ruptures.first.tolist(),
        ruptures.last.tolist(),
        strict=True,
    ):
        by_year.setdefault((run, year), []).append((first, last))
    # Ruptures in one year never touch: neighbours join into one.
    for blocks in by_year.values():
        blocks.sort()
        for a, b in itertools.pairwise(blocks):
            assert b[0] > a[1] + 1
    # With a correlation length far under the section spacing, the sections
    # rupture independently, each at its rate for the gap reached in 2024.
    first_year = ruptures.year == 0
    for section in (0, 3, 7):
        covers = (ruptures.first <= section) & (section <= ruptures.last)
        broke = int(np.sum(first_year & covers))
        rate = yearly(ELAPSED[section], RECURRENCE[section], APERIODICITY[section])
        spread = math.sqrt(rate * (1 - rate) / runs)
        assert abs(broke / runs - rate) < 4 * spread


def test_exceedance_counts_ruptures_and_windows() -> None:
    every = scenarios()
    # One gauge whose peak in metres is the rupture's number of sections, at
    # every position down dip and for every slip realization.
    uniform = np.array([[float(s.size.sections)] for s in every])
    peaks = Peaks(uniform, np.zeros_like(uniform), np.repeat(uniform[:, None], 4, 1))
    ruptures = Ruptures(
        run=np.array([0, 0, 2]),
        year=np.array([3, 9, 1]),
        first=np.array([0, 2, 0]),
        last=np.array([0, 4, 7]),
    )
    thresholds = np.array([1.0, 2.5, 8.0])

    hazard = assess(peaks, every, ruptures, 3, thresholds, np.random.default_rng(0))

    third = 1 / 3
    np.testing.assert_allclose(hazard.share[[0, 2, 7]], third)
    np.testing.assert_allclose(hazard.at_least_one[[0, 2, 7]], third)
    assert hazard.share.sum() == pytest.approx(1.0)
    for exceedance in (hazard.uniform, hazard.stochastic):
        np.testing.assert_allclose(
            exceedance.per_rupture[:, 0], [1.0, 2 * third, third]
        )
        # The runs' highest peaks are 3, none and 8 metres.
        np.testing.assert_allclose(
            exceedance.in_window[:, 0], [2 * third, 2 * third, third]
        )


def test_the_assessment_runs_from_saved_greens_functions(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # Random Green's functions stand in for the zone's: the run reads them
    # back instead of propagating 640 subfaults.
    rng = np.random.default_rng(1)
    time = np.arange(0.0, 3 * 3600.0 + 1, 600.0)
    placements = [Placement(p, 0, 0, p.lon, p.lat, 20.0, 0.0) for p in PORTS]
    unit = Greens(
        time=time,
        heights=rng.normal(0.0, 1e-3, (time.size, len(PORTS), 640)),
        placements=placements,
        dt=1.0,
    )
    path = tmp_path / "zone.greens"
    out = tmp_path / "results"

    with pytest.raises(SystemExit):
        main(["--greens", str(tmp_path / "missing.npz")])
    # Records of another geometry, here none saved, would give wrong heights.
    write_greens(path, unit)
    with pytest.raises(SystemExit):
        main(["--greens", str(path), "--out", str(out)])
    capsys.readouterr()
    write_greens(path, dataclasses.replace(unit, faults=geometry(zone())))
    main(
        [
            "--greens",
            str(path),
            "--out",
            str(out),
            "--runs",
            "300",
            "--realizations",
            "2",
            "--terms",
            "5",
        ]
    )

    report = json.loads((out / "hazard.json").read_text())
    assert report["runs"] == 300
    assert [s["mw"] for s in report["sizes"]] == [s.mw for s in SIZES]
    chorrillos = report["exceedance"]["uniform"]["Chorrillos"]
    assert len(chorrillos["in_window"]) == len(report["thresholds"])
    assert "| Chorrillos |" in capsys.readouterr().out
