"""A sea-level record: heights at UTC instants."""

from dataclasses import dataclass

import numpy as np
import numpy.typing as npt

from tsunami.source.geo import Array

type Instants = npt.NDArray[np.datetime64]


@dataclass(frozen=True)
class Series:
    """Sea level in metres at increasing UTC instants, to the second.

    A gap is a missing instant, not a NaN, so the spacing may change along a
    record: DART buoys report every 15 minutes and every minute or 15 s
    while an event triggers them.
    """

    time: Instants
    height: Array

    def __post_init__(self) -> None:
        if self.time.shape != self.height.shape or self.time.ndim != 1:
            raise ValueError("time and height must be one-dimensional and match")
        if np.any(np.diff(self.time) <= np.timedelta64(0, "s")):
            raise ValueError("time must increase")

    def seconds_since(self, origin: np.datetime64) -> Array:
        """Return each instant as seconds after origin."""
        return (self.time - origin) / np.timedelta64(1, "s")

    def window(self, start: np.datetime64, end: np.datetime64) -> Series:
        """Return the samples from start to end, both included."""
        keep = (self.time >= start) & (self.time <= end)
        return Series(time=self.time[keep], height=self.height[keep])


def utc(text: str) -> np.datetime64:
    """Parse an ISO 8601 UTC instant such as 2007-08-15T23:40:57."""
    return np.datetime64(text, "s")
