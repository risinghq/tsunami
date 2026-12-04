import logging
from pathlib import Path
from typing import Any

import numpy as np

from tsdhn.render import tidemap
from tsdhn.render.meca import read_meca_spec
from tsdhn.render.ttt_inverso import WORLD_BATHYMETRY
from tsdhn_ttt import (
    Bathymetry,
    TravelTimeGrid,
    read_bathymetry,
    read_travel_times,
)

logger = logging.getLogger(__name__)

REGION = {"west": 120.0, "east": 300.0, "south": -65.0, "north": 61.0}
MAP_WIDTH_MM = 160.0
# GMT `meca -Sa0.29c`: the ball is 2.9 mm across at Mw 5.
MECA_SCALE_MM = 2.9
GREY_PEN = {"width_pt": 0.5, "color": "#4d4d4d"}
DEPTH_GRID = "map-depth"
TTT_GRID = "map-ttt"


def _centres(
    grid: Bathymetry | TravelTimeGrid, values: np.ndarray
) -> tuple[float, float, float, float]:
    """The outer cell centres of a GMT native grid, either registration."""
    if not grid.node_offset:
        return (grid.x_min, grid.x_max, grid.y_min, grid.y_max)
    ny, nx = values.shape
    dx = (grid.x_max - grid.x_min) / nx / 2
    dy = (grid.y_max - grid.y_min) / ny / 2
    return (grid.x_min + dx, grid.x_max - dx, grid.y_min + dy, grid.y_max - dy)


def build_spec(meca: dict[str, Any]) -> tidemap.Spec:
    """The arrival-time map over the depth and travel-time grids beside it."""
    return {
        "projection": {"kind": "mercator"},
        "region": REGION,
        "width_mm": MAP_WIDTH_MM,
        "layers": [
            {
                "kind": "grid",
                "path": DEPTH_GRID,
                "ramp": "ocean",
                "range": [-8000, 0],
                "below": "clamp",
            },
            {
                "kind": "coast",
                "land": "#d9d9d9",
                "shore": GREY_PEN,
                "borders": GREY_PEN,
            },
            {
                "kind": "contours",
                "path": TTT_GRID,
                "interval": 1,
                "pen": {"width_pt": 1, "color": "#4d4d4d", "dash": [4, 2]},
                "label": {"suffix": "h", "size_pt": 9},
            },
            tidemap.beachball(meca, MECA_SCALE_MM, "#000000"),
        ],
        "frame": {"annotate": 20, "tick": 10, "sides": "WsNe", "font_pt": 9},
    }


def generate_ttt_map(working_dir: Path, model_dir: Path) -> None:
    """Draw `ttt.pdf` over the model's world bathymetry and `ttt.b`."""
    grd_file = model_dir / WORLD_BATHYMETRY
    tttb_file = working_dir / "ttt.b"
    meca_file = working_dir / "meca.dat"
    output_file = working_dir / "ttt.pdf"

    for file in (grd_file, tttb_file, meca_file):
        if not file.exists():
            raise FileNotFoundError(f"Required file {file} not found.")

    depth = read_bathymetry(grd_file)
    tidemap.write_grid(
        working_dir / DEPTH_GRID, depth.depth, _centres(depth, depth.depth), "m"
    )
    times = read_travel_times(tttb_file)
    tidemap.write_grid(
        working_dir / TTT_GRID, times.hours, _centres(times, times.hours), "h"
    )
    spec = build_spec(dict(read_meca_spec(meca_file)))
    tidemap.render(spec, working_dir / "ttt.map.json", output_file)
    logger.info("TTT map generated: %s", output_file)
