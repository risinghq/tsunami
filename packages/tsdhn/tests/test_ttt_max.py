from pathlib import Path

import numpy as np
import pytest

from tsdhn.render.ttt_max import process_tsunami_data

STEPS = 1681
STATIONS = 17
TALARA = 2  # green.dat column: time first, then La Cruz, then Talara.
TALARA_FACTOR = (183.1 / 20.0) ** 0.25


def write_green(work_dir: Path, talara_peak: float) -> None:
    data = np.zeros((STEPS, STATIONS + 1))
    data[:, 0] = np.arange(STEPS)  # minutes, as the model writes it
    data[10, TALARA] = talara_peak
    (work_dir / "zfolder").mkdir()
    np.savetxt(work_dir / "zfolder" / "green.dat", data)


def test_ttt_max_lists_each_station_first_arrival_and_scaled_peak(
    tmp_path: Path,
) -> None:
    write_green(tmp_path, 0.5)

    process_tsunami_data(tmp_path)

    rows = (tmp_path / "ttt_max.dat").read_text().splitlines()
    assert len(rows) == STATIONS
    assert rows[0] == "   0.0  0.00"
    arrival, peak = rows[1].split()
    assert float(arrival) == 11.0
    assert float(peak) == pytest.approx(0.5 * TALARA_FACTOR, abs=0.005)


def test_green_rev_holds_hours_and_the_scaled_report_stations(tmp_path: Path) -> None:
    write_green(tmp_path, 0.5)

    process_tsunami_data(tmp_path)

    rev = np.loadtxt(tmp_path / "zfolder" / "green_rev.dat")
    assert rev.shape == (STEPS, 4)
    assert rev[60, 0] == pytest.approx(1.0)
    assert rev[10, 1] == pytest.approx(0.5 * TALARA_FACTOR)
    assert not rev[:, 2:].any()


@pytest.mark.parametrize(
    ("talara_peak", "top_tick"),
    [(0.05, ">0.1</text>"), (0.5, ">1</text>"), (10.0, ">5</text>")],
)
def test_mareogram_panel_range_follows_the_largest_peak(
    tmp_path: Path, talara_peak: float, top_tick: str
) -> None:
    write_green(tmp_path, talara_peak)

    process_tsunami_data(tmp_path)

    svg = (tmp_path / "mareograma.svg").read_text()
    assert svg.startswith("<svg")
    assert svg.count("<polyline") == 3
    for station in ("Talara", "Callao", "Matarani"):
        assert f">{station}</text>" in svg
    assert top_tick in svg


def test_a_missing_green_dat_is_reported(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match=r"green\.dat"):
        process_tsunami_data(tmp_path)
