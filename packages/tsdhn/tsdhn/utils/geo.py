from typing import Any

import numpy as np

from tsdhn.constants import MEAN_EARTH_KILOMETERS_PER_DEGREE


def to_0_360(lon: Any) -> Any:
    """Convert longitudes to the 0..360 frame of the model grids."""
    return lon % 360.0


def calculate_distance_to_coast(
    coast_points: np.ndarray, lon0: float, lat0: float
) -> float:
    distances = np.hypot(coast_points[:, 0] - lon0, coast_points[:, 1] - lat0)
    min_deg: np.floating[Any] = distances.min()
    return float(min_deg) * MEAN_EARTH_KILOMETERS_PER_DEGREE


LAND_NEAR_COAST_WARNING = "El epicentro está en tierra, pero podría generar un tsunami"
LAND_NO_TSUNAMI_WARNING = "El epicentro está en tierra. NO genera tsunami"
SEA_NO_TSUNAMI_WARNING = "El epicentro está en el mar y NO genera tsunami"
NO_TSUNAMI_WARNING = "NO genera tsunami"

SEA_TSUNAMI_TIERS: tuple[tuple[float, str], ...] = (
    (8.8, "Genera un tsunami grande y destructivo"),
    (8.3995, "Genera un tsunami potencialmente destructivo"),
    (7.9, "Genera un tsunami pequeño"),
    (7.0, "Probable tsunami pequeño y local"),
)


def determine_tsunami_warning(Mw: float, h: float, h0: float, dist_min: float) -> str:
    if h0 > 0:
        if dist_min < 50:
            return LAND_NEAR_COAST_WARNING
        return LAND_NO_TSUNAMI_WARNING
    if h > 60 or Mw < 7.0:
        return SEA_NO_TSUNAMI_WARNING
    for threshold, message in SEA_TSUNAMI_TIERS:
        if Mw >= threshold:
            return message
    return NO_TSUNAMI_WARNING


def determine_epicenter_location(h0: float, dist_min: float) -> str:
    if h0 > 0:
        return "tierra" if dist_min > 50 else "tierra cerca de costa"
    return "mar"
