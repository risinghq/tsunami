"""The coasts a forecast can flood, and the elevation models each one has."""

import json
from dataclasses import dataclass
from importlib.resources import files

from tsunami.inundation.box import Box

__all__ = ["FloodCoast", "load_coasts"]


@dataclass(frozen=True)
class FloodCoast:
    """A coast with a prepared file in the model directory.

    terrains names the grounds the file holds, the default first.
    """

    id: str
    name: str
    box: Box
    terrains: tuple[str, ...]

    @property
    def file(self) -> str:
        """The prepared file's path inside the model directory."""
        return f"coasts/{self.id}.h5"


def load_coasts() -> dict[str, FloodCoast]:
    """The coasts in `tsdhn/data/coasts.json` by id, north to south."""
    text = files("tsdhn.data").joinpath("coasts.json").read_text(encoding="utf-8")
    return {
        coast["id"]: FloodCoast(
            id=coast["id"],
            name=coast["name"],
            box=Box(**coast["box"]),
            terrains=tuple(coast["terrains"]),
        )
        for coast in json.loads(text)
    }
