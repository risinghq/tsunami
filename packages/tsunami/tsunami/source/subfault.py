"""One rectangular dislocation, the unit every source reader produces."""

import math
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Subfault:
    """A rectangle of uniform slip in an elastic half-space.

    Lengths are in metres and angles in degrees. `lon`, `lat` and `depth`
    place the centre of the rectangle. Strike is clockwise from north with the
    fault dipping to its right. Rake is measured in the fault plane from the
    strike direction, 90 for a pure thrust. `opening` is tensile slip.
    `rupture_time` is seconds after the origin, when the source gives one.
    """

    lon: float
    lat: float
    depth: float
    strike: float
    dip: float
    rake: float
    length: float
    width: float
    slip: float
    opening: float = 0.0
    rupture_time: float | None = None

    def __post_init__(self) -> None:
        if self.length <= 0 or self.width <= 0:
            raise ValueError("a subfault needs a positive length and width")
        if not 0 <= self.dip <= 90:
            raise ValueError(f"dip {self.dip} is outside 0..90 degrees")
        # One metre absorbs the rounding of depths printed in kilometres.
        if self.top_depth < -1.0:
            raise ValueError(
                f"the subfault reaches {-self.top_depth:.0f} m above the surface"
            )

    @property
    def top_depth(self) -> float:
        """Depth of the upper edge in metres."""
        return self.depth - 0.5 * self.width * math.sin(math.radians(self.dip))

    def moment(self, rigidity: float) -> float:
        """Seismic moment in N m for a rigidity in Pa."""
        return rigidity * self.length * self.width * self.slip
