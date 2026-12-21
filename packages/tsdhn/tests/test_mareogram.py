from pathlib import Path

import numpy as np
import pytest

from tsdhn.legacy.render.mareogram import STATION_FACTORS, plot_mareogram

STEPS = 1681
TALARA = 1  # gauge column: La Cruz, then Talara.
TALARA_FACTOR = (183.1 / 20.0) ** 0.25
MINUTES = np.arange(STEPS, dtype=np.float64)


def gauges(talara_peak: float) -> np.ndarray:
    data = np.zeros((STEPS, len(STATION_FACTORS)))
    data[10, TALARA] = talara_peak
    return data


@pytest.mark.parametrize(
    ("talara_peak", "top_tick"),
    [(0.05, ">0.1</text>"), (0.5, ">1</text>"), (10.0, ">5</text>")],
)
def test_mareogram_panel_range_follows_the_largest_scaled_peak(
    tmp_path: Path, talara_peak: float, top_tick: str
) -> None:
    plot_mareogram(tmp_path, MINUTES, gauges(talara_peak))

    svg = (tmp_path / "mareograma.svg").read_text()
    assert svg.startswith("<svg")
    assert svg.count("<polyline") == 3
    for station in ("Talara", "Callao", "Matarani"):
        assert f">{station}</text>" in svg
    assert top_tick in svg
    assert [path.name for path in tmp_path.iterdir()] == ["mareograma.svg"]


def test_the_talara_panel_plots_the_scaled_height_against_hours(
    tmp_path: Path,
) -> None:
    # 0.5 m times the Talara factor is 0.87 m, inside the 1 m panel range.
    plot_mareogram(tmp_path, MINUTES, gauges(0.5))

    svg = (tmp_path / "mareograma.svg").read_text()
    talara = svg.split('<polyline points="')[1].split('"')[0].split()
    # The plot is 620 px over 28 h. The panel is 120 px over +-1 m, top at 28 px.
    x = 72 + (10 / 60) / 28 * 620
    y = 28 + (1 - 0.5 * TALARA_FACTOR) / 2 * 120
    assert talara[10] == f"{x:.2f},{y:.2f}"
