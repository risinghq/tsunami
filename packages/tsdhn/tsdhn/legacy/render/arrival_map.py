from pathlib import Path

import numpy as np

from tsdhn.legacy.render import tidemap
from tsdhn.legacy.render.meca import MecaSpec
from tsdhn_ttt import Bathymetry

REGION = {"west": 120.0, "east": 300.0, "south": -65.0, "north": 61.0}
MAP_WIDTH_MM = 160.0
# GMT `meca -Sa0.29c`: the ball is 2.9 mm across at Mw 5.
MECA_SCALE_MM = 2.9
GREY_PEN = {"width_pt": 0.5, "color": "#4d4d4d"}
DEPTH_GRID = "map-depth"
TTT_GRID = "map-ttt"


def _centres(grid: Bathymetry) -> tuple[float, float, float, float]:
    """The outer cell centres of a GMT native grid, either registration."""
    if not grid.node_offset:
        return (grid.x_min, grid.x_max, grid.y_min, grid.y_max)
    ny, nx = grid.depth.shape
    dx = (grid.x_max - grid.x_min) / nx / 2
    dy = (grid.y_max - grid.y_min) / ny / 2
    return (grid.x_min + dx, grid.x_max - dx, grid.y_min + dy, grid.y_max - dy)


def build_spec(meca: MecaSpec) -> tidemap.Spec:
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


def draw_arrival_map(
    work_dir: Path, bathymetry: Bathymetry, hours: np.ndarray, meca: MecaSpec
) -> None:
    """Draw `ttt.pdf`: the arrival `hours` over the world `bathymetry`.

    `hours` lies on the bathymetry's grid.
    """
    centres = _centres(bathymetry)
    tidemap.write_grid(work_dir / DEPTH_GRID, bathymetry.depth, centres, "m")
    # The map's contours trace the single-precision times `ttt.b` stored.
    tidemap.write_grid(work_dir / TTT_GRID, hours.astype(np.float32), centres, "h")
    tidemap.render(build_spec(meca), work_dir / "ttt.map.json", work_dir / "ttt.pdf")
