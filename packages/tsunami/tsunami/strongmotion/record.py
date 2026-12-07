"""A three-component acceleration record from one station."""

from dataclasses import dataclass

import numpy as np

from tsunami.source.geo import Array


@dataclass(frozen=True)
class Record:
    """Ground acceleration in m/s² at one station, sampled every `step` seconds.

    `start` is the UTC instant of the first sample. The three components share
    the sampling and the length.
    """

    station: str
    lon: float
    lat: float
    start: np.datetime64
    step: float
    vertical: Array
    north: Array
    east: Array

    def __post_init__(self) -> None:
        shapes = {self.vertical.shape, self.north.shape, self.east.shape}
        if len(shapes) != 1 or self.vertical.ndim != 1:
            raise ValueError("the components must be one-dimensional and match")
        if self.step <= 0.0:
            raise ValueError("step must be positive")

    @property
    def components(self) -> dict[str, Array]:
        """Return the components by their usual letter: Z, N and E."""
        return {"Z": self.vertical, "N": self.north, "E": self.east}
