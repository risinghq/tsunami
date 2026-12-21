"""Grids and specs handed to the tidemap binary."""

import json
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from tsdhn.legacy.render import tidemap


def _read(stem: Path) -> tuple[dict[str, Any], np.ndarray]:
    header = json.loads(stem.with_suffix(".json").read_text())
    raw = np.fromfile(stem.with_suffix(".u16"), dtype="<u2")
    return header, raw.reshape(header["height"], header["width"])


def test_a_grid_keeps_its_values_to_one_step_and_marks_nan(tmp_path: Path) -> None:
    values = np.array([[-2.0, 0.5, np.nan], [1.0, 3.0, 2.25]])

    tidemap.write_grid(tmp_path / "g", values, (10.0, 12.0, -1.0, 0.0), unit="m")

    header, raw = _read(tmp_path / "g")
    assert (header["west"], header["east"], header["south"], header["north"]) == (
        10.0,
        12.0,
        -1.0,
        0.0,
    )
    assert header["unit"] == "m"
    assert raw[0, 2] == tidemap.NODATA
    finite = np.isfinite(values)
    decoded = raw[finite] * header["scale"] + header["offset"]
    step = 5.0 / (tidemap.NODATA - 1)
    np.testing.assert_allclose(decoded, values[finite], atol=step / 2)
    assert raw[finite].max() == tidemap.NODATA - 1


def test_a_flat_grid_stores_its_one_value(tmp_path: Path) -> None:
    tidemap.write_grid(tmp_path / "g", np.full((2, 2), 4.0), (0.0, 1.0, 0.0, 1.0))

    header, raw = _read(tmp_path / "g")

    assert (raw == 0).all()
    assert header["offset"] == 4.0


def test_a_failed_render_reports_tidemap_stderr(tmp_path: Path) -> None:
    with pytest.raises(RuntimeError, match="tidemap failed"):
        tidemap.render(
            {"layers": "not a list"}, tmp_path / "s.json", tmp_path / "o.svg"
        )


def test_a_missing_binary_is_named(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr("sysconfig.get_path", lambda name: str(tmp_path))
    monkeypatch.setenv("PATH", str(tmp_path))

    with pytest.raises(FileNotFoundError, match="tidemap is not installed"):
        tidemap.binary()
