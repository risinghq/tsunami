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


@pytest.mark.parametrize(
    ("talara_peak", "top_tick"),
    [(0.05, ">0.1</text>"), (0.5, ">1</text>"), (10.0, ">5</text>")],
)
def test_mareogram_panel_range_follows_the_largest_scaled_peak(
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
    assert sorted(path.name for path in tmp_path.rglob("*")) == [
        "green.dat",
        "mareograma.svg",
        "zfolder",
    ]


def test_the_talara_panel_plots_the_scaled_height_against_hours(
    tmp_path: Path,
) -> None:
    # 0.5 m times the Talara factor is 0.87 m, inside the 1 m panel range.
    write_green(tmp_path, 0.5)

    process_tsunami_data(tmp_path)

    svg = (tmp_path / "mareograma.svg").read_text()
    talara = svg.split('<polyline points="')[1].split('"')[0].split()
    # Plot width 620 px over 28 h; panel 120 px over +-1 m, top at 28 px.
    x = 72 + (10 / 60) / 28 * 620
    y = 28 + (1 - 0.5 * TALARA_FACTOR) / 2 * 120
    assert talara[10] == f"{x:.2f},{y:.2f}"


def test_a_missing_green_dat_is_reported(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match=r"green\.dat"):
        process_tsunami_data(tmp_path)
