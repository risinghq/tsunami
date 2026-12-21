"""The order of the legacy stages and what each hands the next.

The fault plane, uplift and bathymetry run for real on the model directory.
The solvers and the renderers are replaced: the golden test runs them.
"""

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from tsdhn.domain import EarthquakeInput
from tsdhn.legacy import model as legacy
from tsdhn.legacy.model import SOLVER_DIR, STAGES, run_legacy
from tsdhn.legacy.propagation import Propagation
from tsdhn_ttt import TravelTimes
from tsunami import gridfile

MODEL_DIR = Path(__file__).resolve().parents[3] / "model"
ALASKA_1964 = EarthquakeInput(
    Mw=9.0, h=12.0, lat0=56.0, lon0=-156.0, origin=datetime(1964, 3, 28, tzinfo=UTC)
)

WAVES = Propagation(
    zmax=np.array([[0.0, 1.25], [2.5, 0.0]], dtype=np.float32),
    minutes=np.array([1.0, 2.0]),
    gauges=np.array([[0.1, -0.2], [0.3, 0.4]]),
    arrival=np.array([[np.nan, 120.0], [60.0, np.nan]], dtype=np.float32),
    frames=np.array([[[0.5]]], dtype=np.float32),
    frame_seconds=np.array([60.0]),
    wet=np.array([[True, True], [False, True]]),
)


def test_each_stage_is_announced_before_it_runs(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    events: list[tuple[str, Any]] = []
    hours = np.zeros((1, 1))

    def propagate(
        window: Any, sea_floor: np.ndarray, model_dir: Path, ckpt: Path
    ) -> Propagation:
        events.append(("propagate", (sea_floor.dtype, ckpt)))
        return WAVES

    def travel_times(bathymetry: Any, lon: float, lat: float) -> TravelTimes:
        events.append(("travel_times", (lon, lat)))
        return TravelTimes(hours=hours, source_slope_s_per_km=0.0, unreached=0)

    def draw_max_height_map(work_dir: Path, zmax: np.ndarray, meca: Any) -> None:
        events.append(("draw_max_height_map", zmax is WAVES.zmax))

    def plot_mareogram(work_dir: Path, minutes: np.ndarray, gauges: Any) -> None:
        events.append(("plot_mareogram", gauges is WAVES.gauges))

    def draw_arrival_map(work_dir: Path, bathymetry: Any, h: Any, meca: Any) -> None:
        events.append(("draw_arrival_map", (h is hours, bathymetry.depth.shape)))

    for name, fake in {
        "propagate": propagate,
        "travel_times": travel_times,
        "draw_max_height_map": draw_max_height_map,
        "plot_mareogram": plot_mareogram,
        "draw_arrival_map": draw_arrival_map,
    }.items():
        monkeypatch.setattr(legacy, name, fake)

    run_legacy(ALASKA_1964, MODEL_DIR, tmp_path, lambda s: events.append((s, None)))

    assert [name for name, _ in events] == [
        "fault_plane",
        "uplift",
        "propagation",
        "propagate",
        "max_height_map",
        "draw_max_height_map",
        "mareogram",
        "plot_mareogram",
        "arrival_times",
        "travel_times",
        "arrival_map",
        "draw_arrival_map",
    ]
    assert [name for name, detail in events if detail is None] == list(STAGES)
    seen = dict(events)
    assert seen["propagate"] == (np.float32, tmp_path / legacy.CHECKPOINT)
    # The maps place the epicentre as meca.dat held it, in the 0..360 frame.
    assert seen["travel_times"] == (204.0, 56.0)
    assert seen["draw_max_height_map"]
    assert seen["plot_mareogram"]
    assert seen["draw_arrival_map"] == (True, (2536, 2701))
    solver = tmp_path / SOLVER_DIR
    assert (solver / "green.dat").read_text() == (
        "    1.0  0.100 -0.200\n    2.0  0.300  0.400\n"
    )
    assert (solver / "zmax_a.grd").read_text() == "   0.000   1.250\n   2.500   0.000\n"
    # The web map layers: rows north to south, columns west to east, land and
    # never-reached sea as no data.
    layers = tmp_path / "forecast"
    zmax = np.frombuffer((layers / "zmax.u16").read_bytes(), "<u2").reshape(2, 2)
    zmax_scale = json.loads((layers / "zmax.json").read_text())["scale"]
    assert zmax[0, 0] == round(1.25 / zmax_scale)
    assert zmax[1, 1] == gridfile.NODATA
    assert zmax[0, 1] == 0
    arrival = np.frombuffer((layers / "arrival.u16").read_bytes(), "<u2")
    assert (arrival.reshape(2, 2) == gridfile.NODATA).sum() == 3
    frames = json.loads((layers / "frames.json").read_text())
    assert (frames["count"], frames["time"], frames["width"]) == (1, [60.0], 1)
    assert (layers / "frames.i8").read_bytes() == bytes([127])
