import logging
from pathlib import Path
from typing import Any

import numpy as np

from tsdhn.constants import MAX_HEIGHT_MAP_KILOMETERS_PER_DEGREE
from tsdhn.legacy.render import tidemap
from tsdhn.legacy.render.meca import MecaSpec
from tsdhn.stations import Station, load_stations

logger = logging.getLogger(__name__)

MAX_WAVE_HEIGHT_METERS = 12.0
LEGACY_GRID_DECIMALS = 2
# The legacy map centres a Lambert azimuthal projection here and marks the
# centre with a cross.
CENTRE = (210.0, -10.0)
MAP_WIDTH_MM = 127.0
# GMT's polar palette over -0.5..0.5 m, clamped: any rise above half a metre
# shows red.
HEIGHT_RAMP = ["#0000ff", "#ffffff", "#ff0000"]
HEIGHT_RANGE = [-0.5, 0.5]
# GMT `meca -Sa0.23c`: the ball is 2.3 mm across at Mw 5.
MECA_SCALE_MM = 2.3
# The legacy map draws each triangle a degree west of its station, offshore.
STATION_SHIFT_DEGREES = 1.0
BLACK_PEN = {"width_pt": 0.5, "color": "#000000"}
BOLD_10 = {"size_pt": 10, "bold": True, "color": "#000000"}


# The legacy map places the solver's 240 arc-second cells from this south-west
# corner, with a cell of 7412.9951096 m at 111.1994 km per degree.
WEST_EDGE = 128.02777778
SOUTH_EDGE = -76.00555556
CELL_DEGREES = 7412.9951096 / 1000.0 / MAX_HEIGHT_MAP_KILOMETERS_PER_DEGREE


def cell_centres(shape: tuple[int, ...]) -> tuple[float, float, float, float]:
    """West, east, south and north centres of a map grid of `shape`."""
    nrows, ncols = shape
    half = CELL_DEGREES / 2
    return (
        WEST_EDGE + half,
        WEST_EDGE + ncols * CELL_DEGREES - half,
        SOUTH_EDGE + half,
        SOUTH_EDGE + nrows * CELL_DEGREES - half,
    )


def map_grid(zmax: np.ndarray) -> np.ndarray:
    """The solver's (lon, lat) maximum heights as a map grid, north row first."""
    return normalize_max_height_grid(np.flipud(zmax.T))


def normalize_max_height_grid(max_height_grid: np.ndarray) -> np.ndarray:
    """Rescale solver values for display with a 12 m maximum."""
    finite_values = max_height_grid[np.isfinite(max_height_grid)]
    if finite_values.size == 0:
        return np.zeros_like(max_height_grid, dtype=np.float32)

    max_value = np.max(finite_values)
    if max_value == 0:
        return np.zeros_like(max_height_grid, dtype=np.float32)

    normalized_grid = (MAX_WAVE_HEIGHT_METERS * max_height_grid) / max_value

    return np.asarray(
        np.round(normalized_grid, LEGACY_GRID_DECIMALS),
        dtype=np.float32,
    )


def station_layer(stations: list[Station]) -> dict[str, Any] | None:
    active = [s for s in stations if s.active]
    if not active:
        logger.warning("No active tidal stations found")
        return None
    return {
        "kind": "markers",
        "shape": "triangle",
        "size_mm": 3.5,
        "fill": "#0000ff",
        "pen": BLACK_PEN,
        "label": BOLD_10,
        "points": [
            {
                "lon": (s.lon % 360) - STATION_SHIFT_DEGREES,
                "lat": s.lat,
                "label": s.code,
            }
            for s in active
        ],
    }


def build_spec(grid_path: str, stations: list[Station], meca: MecaSpec) -> tidemap.Spec:
    """The maximum-height map over the grid at `grid_path`, showing the
    hemisphere about the Pacific centre as GMT draws -JA over this grid."""
    layers: list[dict[str, Any]] = [
        {
            "kind": "grid",
            "path": grid_path,
            "ramp": HEIGHT_RAMP,
            "range": HEIGHT_RANGE,
            "below": "clamp",
            "above": "clamp",
        },
        {
            "kind": "coast",
            "land": "#bebebe",
            "shore": BLACK_PEN,
            "borders": BLACK_PEN,
        },
    ]
    markers = station_layer(stations)
    if markers is not None:
        layers.append(markers)
    layers.append(tidemap.beachball(meca, MECA_SCALE_MM, "#0000ff"))
    lon, lat = CENTRE
    layers += [
        {
            "kind": "text",
            "lon": lon,
            "lat": lat,
            "text": "+",
            "font": {"size_pt": 16, "bold": True, "color": "#000000"},
        },
        {
            "kind": "text",
            "lon": lon,
            "lat": lat + 20,
            "text": "PACIFIC OCEAN",
            "font": BOLD_10,
        },
    ]
    return {
        "projection": {"kind": "azimuthal", "lon": lon, "lat": lat},
        "width_mm": MAP_WIDTH_MM,
        "layers": layers,
    }


def draw_max_height_map(work_dir: Path, zmax: np.ndarray, meca: MecaSpec) -> None:
    """Draw `maxola.pdf` from the solver's maximum heights."""
    heights = map_grid(zmax)
    tidemap.write_grid(work_dir / "maxola", heights, cell_centres(heights.shape), "m")
    spec = build_spec("maxola", load_stations(), meca)
    tidemap.render(spec, work_dir / "maxola.map.json", work_dir / "maxola.pdf")
    logger.info("Tsunami visualization created: %s", work_dir / "maxola.pdf")
