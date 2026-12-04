"""The Peruvian tide-gauge stations both models report on."""

from dataclasses import dataclass
from importlib.resources import files

import yaml

__all__ = ["Station", "load_stations"]


@dataclass(frozen=True)
class Station:
    name: str
    lon: float
    lat: float
    code: str
    # Stations the maximum-height map marks.
    active: bool


def load_stations() -> list[Station]:
    """The stations in `tsdhn/data/stations.yml`, north to south."""
    with files("tsdhn.data").joinpath("stations.yml").open(encoding="utf-8") as f:
        data = yaml.safe_load(f)
    return [
        Station(
            name=s["name"],
            lon=float(s["lon"]),
            lat=float(s["lat"]),
            code=s["code"],
            active=bool(s["active"]),
        )
        for s in data["stations"]
    ]
