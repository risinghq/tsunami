import logging
from pathlib import Path

from tsdhn.render.meca import read_meca_spec
from tsdhn_ttt import read_bathymetry, travel_times, write_travel_times

logger = logging.getLogger(__name__)

WORLD_BATHYMETRY = "ttt_mundo/cortado.i2"


def ttt_inverso_python(working_dir: Path, model_dir: Path) -> None:
    """Write the travel-time grid `ttt.b` from the meca.dat epicenter."""
    meca_path = working_dir / "meca.dat"
    if not meca_path.exists():
        raise FileNotFoundError(f"Required file {meca_path} not found.")

    meca_spec = read_meca_spec(meca_path)
    epicenter = (meca_spec["longitude"], meca_spec["latitude"])
    bathymetry = read_bathymetry(model_dir / WORLD_BATHYMETRY)
    result = travel_times(bathymetry, *epicenter)
    write_travel_times(
        working_dir / "ttt.b",
        bathymetry,
        result.hours,
        epicenter,
        result.source_slope_s_per_km,
    )
    logger.info("Travel times written for epicenter %.2f/%.2f.", *epicenter)
