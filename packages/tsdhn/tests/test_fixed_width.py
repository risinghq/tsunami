from pathlib import Path

import numpy as np
import pytest

from tsdhn.legacy.fixed_width import (
    rounded,
    rounded_float32,
    write_gauges,
    write_max_heights,
)


def test_rounded_matches_printed_text() -> None:
    assert rounded(-12.345678, 2) == -12.35
    assert rounded(0.125, 2) == float("0.12")


def test_rounded_float32_matches_parsing_printed_text() -> None:
    rng = np.random.default_rng(7)
    values = rng.uniform(-50, 50, 10_000).astype(np.float32)
    printed = np.array([float(f"{v:.3f}") for v in values])
    np.testing.assert_array_equal(rounded_float32(values, 3), printed)


def test_rounded_float32_rejects_double_input() -> None:
    with pytest.raises(TypeError):
        rounded_float32(np.zeros(2), 3)


def test_write_gauges_uses_the_green_dat_layout(tmp_path: Path) -> None:
    path = tmp_path / "green.dat"
    minutes = np.array([0.0, 1.5])
    gauges = np.array([[0.0, -0.22], [1.234, 12.5]])
    write_gauges(path, minutes, gauges)
    assert path.read_text().splitlines() == [
        "    0.0  0.000 -0.220",
        "    1.5  1.234 12.500",
    ]


def test_write_max_heights_uses_the_zmax_layout(tmp_path: Path) -> None:
    path = tmp_path / "zmax_a.grd"
    write_max_heights(path, np.array([[0.0, 14.441], [0.038, 0.2204]]))
    assert path.read_text().splitlines() == [
        "   0.000  14.441",
        "   0.038   0.220",
    ]
