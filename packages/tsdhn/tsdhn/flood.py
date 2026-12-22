"""The flooding of one coast, run after a forecast that asks for it.

The forecast stops at the 1' cell offshore. This stage runs the same source on
nested grids down to a 1 arc-second box of land (`tsunami.inundation`), on the
elevation model the input names.
"""

import json
import math
from collections.abc import Callable
from pathlib import Path

from tsdhn.coasts import FloodCoast, load_coasts
from tsdhn.domain import EarthquakeInput, Flood
from tsdhn.forecast import BATHYMETRY
from tsdhn.tides import load_tides
from tsunami import gridfile
from tsunami.domain import read_elevation, spacing
from tsunami.flood import Checkpoint
from tsunami.gauges import Gauge
from tsunami.inundation.coast import Coast
from tsunami.inundation.geotiff import write_geotiff
from tsunami.inundation.nested import Inundation, inundate
from tsunami.scenario import Scenario, Window, duration, window
from tsunami.source import scaling_rectangle

__all__ = ["INUNDATION_DIR", "STAGE", "require_flood", "run_flood"]

STAGE = "inundation"
INUNDATION_DIR = "inundation"
CHECKPOINT = "inundation.checkpoint.npz"


def require_flood(data: EarthquakeInput, flood: Flood, model_dir: Path) -> None:
    """Raise unless the source is near enough to the coast and its file is there."""
    coast = load_coasts()[flood.coast]
    for name in (BATHYMETRY, coast.file):
        if not (model_dir / name).is_file():
            raise FileNotFoundError(f"Flood data missing: {model_dir / name}")
    _domain(data.lon0, data.lat0, coast, spacing(model_dir / BATHYMETRY))


def run_flood(
    scenario: Scenario,
    flood: Flood,
    model_dir: Path,
    work_dir: Path,
    on_fraction: Callable[[float], None],
) -> None:
    """Write the water on land and its summary under `INUNDATION_DIR`.

    on_fraction takes the share of the run done at each whole percent. The run
    stops when it raises, and the next call in work_dir continues it.
    """
    coast = load_coasts()[flood.coast]
    bathymetry = model_dir / BATHYMETRY
    domain = _domain(scenario.lon, scenario.lat, coast, spacing(bathymetry))
    coarse = read_elevation(
        bathymetry, domain.west, domain.east, domain.south, domain.north
    )
    sea_level = _sea_level(coast, flood)
    ground = Coast.read(model_dir / coast.file).on(coarse, flood.terrain)
    fault = scaling_rectangle(
        scenario.mw,
        scenario.lon,
        scenario.lat,
        scenario.depth,
        scenario.strike,
        scenario.dip,
        scenario.rake,
    )
    seconds = duration(scenario, [_gauge(coast)])
    percent = 0

    def on_sample(time: float) -> None:
        nonlocal percent
        done = min(100, int(100 * time / seconds))
        if done > percent:
            percent = done
            on_fraction(done / 100)

    result = inundate(
        [fault],
        ground.under(sea_level),
        coast.box,
        seconds,
        on_sample=on_sample,
        checkpoint=Checkpoint(work_dir / CHECKPOINT),
    )
    _write(result, flood, sea_level, seconds, work_dir / INUNDATION_DIR)


def _sea_level(coast: FloodCoast, flood: Flood) -> float:
    """The still sea's height in metres above mean sea level."""
    return load_tides()[coast.gauge].mhw if flood.datum == "mhw" else 0.0


def _gauge(coast: FloodCoast) -> Gauge:
    box = coast.box
    return Gauge(coast.name, (box.west + box.east) / 2, (box.south + box.north) / 2)


def _domain(lon: float, lat: float, coast: FloodCoast, native: float) -> Window:
    """The outer grid's bounds, at the bathymetry's own step.

    A source too far away would need a coarser step, and the 15 arc-second
    level cannot be fed from one.
    """
    source = Scenario(
        mw=0.0, lon=lon, lat=lat, depth=0.0, strike=0.0, dip=0.0, rake=0.0
    )
    domain = window(source, [_gauge(coast)], native)
    if domain.step > native:
        raise ValueError(f"the source at {lat}, {lon} is too far to flood {coast.name}")
    return domain


def _write(
    result: Inundation, flood: Flood, sea_level: float, seconds: float, folder: Path
) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    water = result.on_land()
    gridfile.write(folder / "flood", water.lon, water.lat, water.depth, "m")
    write_geotiff(folder / "flood.tif", water.lon, water.lat, water.depth)
    measured = result.flooding()
    summary = {
        "coast": flood.coast,
        "terrain": flood.terrain,
        "datum": flood.datum,
        "sea_level": sea_level,
        "seconds": round(seconds),
        "area": measured.area,
        "deepest": measured.deepest,
        "deepest_at": _place(measured.deepest_at),
        "reach": measured.reach,
        "reach_at": _place(measured.reach_at),
    }
    (folder / "flooding.json").write_text(json.dumps(summary) + "\n")


def _place(at: tuple[float, float]) -> list[float] | None:
    # A dry coast has no place, and JSON has no NaN.
    return None if any(math.isnan(x) for x in at) else list(at)
