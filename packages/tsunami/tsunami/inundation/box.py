"""A box of longitude and latitude, in degrees."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Box:
    west: float
    east: float
    south: float
    north: float

    @property
    def bounds(self) -> tuple[float, float, float, float]:
        return self.west, self.east, self.south, self.north

    def grow(self, by: float) -> Box:
        return Box(self.west - by, self.east + by, self.south - by, self.north + by)
