"""The Peruvian tide-gauge stations both models report on."""

from dataclasses import dataclass
from importlib.resources import files

import yaml

__all__ = ["Station", "load_stations"]


@dataclass(frozen=True)
class Station:
    """A station the maps mark and the forecast records.

    gauge is the IOC code of the sea-level gauge whose tide stands for the
    station's: its own, or the nearest one on the same coast.
    """

    name: str
    lon: float
    lat: float
    code: str
    gauge: str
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
            gauge=s["gauge"],
            active=bool(s["active"]),
        )
        for s in data["stations"]
    ]
