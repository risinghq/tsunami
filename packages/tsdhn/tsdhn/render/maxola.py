import logging
from dataclasses import dataclass
from importlib.resources import files
from pathlib import Path
from typing import Any

import numpy as np
import yaml

from tsdhn.constants import MAXOLA_GRID_KILOMETERS_PER_DEGREE
from tsdhn.render import tidemap
from tsdhn.render.meca import read_meca_spec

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


@dataclass(frozen=True)
class GridConfig:
    ncols: int = 2461
    nrows: int = 2056
    dx: float = 7412.9951096
    xllcorner: float = 128.02777778
    yllcorner: float = -76.00555556
    cellsize: float = dx / 1000.0 / MAXOLA_GRID_KILOMETERS_PER_DEGREE

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "cellsize",
            self.dx / 1000.0 / MAXOLA_GRID_KILOMETERS_PER_DEGREE,
        )

    @property
    def edges(self) -> tuple[float, float, float, float]:
        """West, east, south and north edges of the outer cells."""
        return (
            self.xllcorner,
            self.xllcorner + self.ncols * self.cellsize,
            self.yllcorner,
            self.yllcorner + self.nrows * self.cellsize,
        )

    @property
    def centres(self) -> tuple[float, float, float, float]:
        """West, east, south and north centres of the outer cells."""
        west, east, south, north = self.edges
        half = self.cellsize / 2
        return (west + half, east - half, south + half, north - half)


@dataclass(frozen=True)
class TidalStation:
    lon: float
    lat: float
    code: str
    name: str
    active: bool = True
    annotation_offset: str = "0.1c"


def load_stations() -> list[TidalStation]:
    stations_path = files("tsdhn.data").joinpath("stations.yml")
    logger.info("Loading stations configuration: %s", stations_path)
    try:
        with stations_path.open("r", encoding="utf-8") as f:
            data = yaml.safe_load(f)

        if not data or "stations" not in data:
            raise ValueError("Invalid stations configuration: 'stations' key missing")

        return [TidalStation(**station) for station in data["stations"]]

    except (yaml.YAMLError, TypeError, KeyError) as e:
        logger.error(f"Failed to parse stations configuration: {e!s}")
        raise ValueError(f"Invalid stations configuration: {e!s}") from e


def process_grid(work_dir: Path, grid_config: GridConfig) -> np.ndarray:
    """The normalised maximum heights, north row first."""
    grid_path = work_dir / "zfolder" / "zmax_a.grd"

    if not grid_path.exists():
        logger.error("Grid file missing: %s", grid_path)
        raise FileNotFoundError(f"Grid file not found: {grid_path}")

    try:
        values = np.loadtxt(grid_path, dtype=np.float32)
        return normalize_max_height_grid(reshape_model_grid(values, grid_config))

    except (ValueError, OSError) as e:
        logger.error("Grid processing failed: %s", e)
        raise RuntimeError("Grid processing error") from e


def reshape_model_grid(values: np.ndarray, grid_config: GridConfig) -> np.ndarray:
    expected_size = grid_config.ncols * grid_config.nrows
    if values.size != expected_size:
        raise ValueError(
            "Unexpected zmax_a.grd size: "
            f"expected {expected_size} values from "
            f"{grid_config.ncols}x{grid_config.nrows} grid, got {values.size}"
        )

    model_grid = values.reshape((grid_config.ncols, grid_config.nrows), order="F")
    return np.flipud(model_grid.T)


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


def station_layer(stations: list[TidalStation]) -> dict[str, Any] | None:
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


def build_spec(
    grid_config: GridConfig,
    grid_path: str,
    stations: list[TidalStation],
    meca: dict[str, Any] | None,
) -> tidemap.Spec:
    """The maximum-height map, drawn over the grid at `grid_path`."""
    west, east, south, north = grid_config.edges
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
    if meca is not None:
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
        "region": {"west": west, "east": east, "south": south, "north": north},
        "width_mm": MAP_WIDTH_MM,
        "layers": layers,
        "frame": {"annotate": 20, "tick": 10, "sides": "WSen"},
    }


def read_meca(work_dir: Path) -> dict[str, Any] | None:
    meca_file = work_dir / "meca.dat"
    if not meca_file.exists():
        return None
    return dict(read_meca_spec(meca_file))


def generate_maxola_plot(work_dir: Path) -> None:
    grid_config = GridConfig()
    heights = process_grid(work_dir, grid_config)
    tidemap.write_grid(work_dir / "maxola", heights, grid_config.centres, "m")
    spec = build_spec(grid_config, "maxola", load_stations(), read_meca(work_dir))
    tidemap.render(spec, work_dir / "maxola.map.json", work_dir / "maxola.pdf")
    logger.info("Tsunami visualization created: %s", work_dir / "maxola.pdf")
