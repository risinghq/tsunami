"""The Peruvian tide-gauge stations both models report on."""

import json
from dataclasses import dataclass
from importlib.resources import files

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
    """The stations in `tsdhn/data/stations.json`, north to south."""
    text = files("tsdhn.data").joinpath("stations.json").read_text(encoding="utf-8")
    return [Station(**station) for station in json.loads(text)]
