import json
import shutil
from pathlib import Path

import pytest
from pisco_grid import pisco_ocean

from tsunami.events.__main__ import main
from tsunami.events.catalogue import EVENTS
from tsunami.events.run import run, sources

DATA = Path(__file__).parent / "data"


def test_an_event_runs_from_cached_inputs_to_a_report(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # The cache already holds the USGS Pisco model, its NCEI readings and
    # four hours of DART 32401, so nothing is downloaded.
    cache = tmp_path / "cache" / "pisco2007"
    cache.mkdir(parents=True)
    shutil.copy(DATA / "pisco.fsp", cache / "finite_fault.fsp")
    shutil.copy(DATA / "pisco_runups.json", cache / "runups.json")
    shutil.copy(DATA / "32401t2007.txt.gz", cache / "32401t2007.txt.gz")
    out = tmp_path / "results"

    main(
        [
            "pisco2007",
            "--bathymetry",
            str(pisco_ocean(tmp_path / "etopo.nc")),
            "--cache",
            str(tmp_path / "cache"),
            "--out",
            str(out),
            "--step",
            "30",
        ]
    )

    assert sorted(p.name for p in out.iterdir()) == [
        "pisco2007-bodywave.json",
        "pisco2007-jimenez.json",
        "pisco2007-rectangle.json",
        "pisco2007-usgs.json",
    ]
    report = json.loads((out / "pisco2007-usgs.json").read_text())
    stations = {s["name"]: s for s in report["stations"]}
    # Santa Barbara lies outside the domain.
    assert sorted(stations) == [
        "ARICA",
        "CALLAO LA PUNTA",
        "D32401 BPR, W-SW OF ARICA, CHILE",
    ]
    dart = stations["D32401 BPR, W-SW OF ARICA, CHILE"]
    # NCEI gives 00:41 on the 16th. The origin is 23:40:57 on the 15th.
    assert dart["ncei_arrival"] == 3603.0
    assert dart["fit"] is not None
    assert 0.0 < dart["model_arrival"] < 4 * 3600.0
    # The record's seismic spikes two to six minutes after the origin stay
    # out of the comparison.
    assert dart["fit"]["arrival_observed"] > 15 * 60.0
    assert stations["ARICA"]["fit"] is None
    assert stations["ARICA"]["cell_depth"] == 4000.0
    assert report["subfaults"] > 1
    rectangle = json.loads((out / "pisco2007-rectangle.json").read_text())
    assert rectangle["subfaults"] == 1
    # bodywave's Pisco plane: 10 cells along strike by 6 down dip.
    bodywave = json.loads((out / "pisco2007-bodywave.json").read_text())
    assert bodywave["subfaults"] == 60
    # Jimenez et al. (2014): eight 45 km squares.
    jimenez = json.loads((out / "pisco2007-jimenez.json").read_text())
    assert jimenez["subfaults"] == 8
    printed = capsys.readouterr().out
    assert "## Pisco, Peru, 2007 (Mw 8.0), usgs" in printed
    assert "| D32401 BPR, W-SW OF ARICA, CHILE | dart | 4000 | 60 |" in printed


def test_a_gauge_records_the_sea_from_its_level_at_the_origin(
    tmp_path: Path,
) -> None:
    # The uplift's tail moves the sea at every gauge at the origin by more
    # than a tenth of a millimetre. The gauges move with the ground, so that
    # is no wave.
    cache = tmp_path / "pisco2007"
    cache.mkdir()
    shutil.copy(DATA / "pisco_runups.json", cache / "runups.json")
    shutil.copy(DATA / "32401t2007.txt.gz", cache / "32401t2007.txt.gz")
    outcome = run(
        EVENTS["pisco2007"],
        "rectangle",
        pisco_ocean(tmp_path / "etopo.nc"),
        cache,
        step=0.5,
        threshold=1e-4,
    )
    assert outcome.stations
    assert all(s.model_arrival > 0.0 for s in outcome.stations)


def test_an_event_runs_from_the_sources_whose_model_it_has() -> None:
    assert sources(EVENTS["pisco2007"]) == (
        "usgs",
        "rectangle",
        "bodywave",
        "jimenez",
    )
    assert sources(EVENTS["maule2010"]) == ("usgs", "rectangle")
    # 1974 predates USGS finite faults.
    assert sources(EVENTS["lima1974"]) == ("rectangle", "jimenez")


def test_an_unknown_event_is_refused(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        main(["atlantis", "--bathymetry", "none.nc"])
    assert "unknown events: atlantis" in capsys.readouterr().err
