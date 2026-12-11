"""The central Peru source zone and rupture scenarios of Davila et al. (2025).

Davila, C., Estrada, M., Ceferino, L., Morales, J., Garcia, F. and Koshimura,
S. (2025). Probabilistic tsunami hazard assessment based on time and space
dependent rupture analysis of the central Peruvian subduction zone. J.
Disaster Res., 20(6), 922-935. doi:10.20965/jdr.2025.p0922

The zone runs 640 km along the trench between the Nazca Ridge and the
Mendaña Fracture Zone and 200 km down dip, in eight sections of 80 km
numbered from the south. A rupture covers whole neighbouring sections. Its
width and uniform slip come from its length (their Table 2), and it slides
down dip in 10 km steps.

The study's zone is a plane at 15° dip. Here each subfault lies on the Slab2
interface instead, whose dip steepens from about 6° at the trench to 22° at
200 km. slab.csv holds the subfaults' centres, depths and dips, and
`python -m tsunami.hazard.slab` rebuilds it from the Slab2 grid.
"""

import csv
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from tsunami.greens import Greens, read_greens
from tsunami.source.subfault import Subfault

STRIKE = 323.0
RAKE = 90.0

# The upper edge starts at the south-east corner and follows the trench axis
# in ETOPO 2022 to within 15 km.
ORIGIN = (-76.9, -14.6)
SLAB = Path(__file__).with_name("slab.csv")

CELL_LENGTH = 20e3
CELL_WIDTH = 10e3
SECTION_CELLS = 4
SECTIONS = 8
ALONG = SECTION_CELLS * SECTIONS
DOWN = 20


@dataclass(frozen=True)
class Size:
    """A row of Table 2: the rupture of `sections` neighbouring sections."""

    sections: int
    mw: float
    width: float
    slip: float

    @property
    def length(self) -> float:
        return self.sections * SECTION_CELLS * CELL_LENGTH

    @property
    def rows(self) -> int:
        return round(self.width / CELL_WIDTH)


SIZES = (
    Size(1, 7.5, 50e3, 0.96),
    Size(2, 7.9, 70e3, 2.15),
    Size(3, 8.2, 90e3, 3.45),
    Size(4, 8.5, 100e3, 4.82),
    Size(5, 8.6, 120e3, 6.25),
    Size(6, 8.8, 130e3, 7.73),
    Size(7, 8.9, 140e3, 9.25),
    Size(8, 9.0, 150e3, 10.81),
)


@dataclass(frozen=True)
class Scenario:
    """A rupture of size.sections sections from `first`, `row` cells down dip."""

    size: Size
    first: int
    row: int

    @property
    def cells(self) -> np.ndarray:
        """Indices of the zone's subfaults the rupture covers."""
        along = np.arange(SECTION_CELLS * self.first, SECTION_CELLS * (self.last + 1))
        down = np.arange(self.row, self.row + self.size.rows)
        index: np.ndarray = (along[:, None] * DOWN + down[None, :]).ravel()
        return index

    @property
    def last(self) -> int:
        return self.first + self.size.sections - 1


def zone() -> list[Subfault]:
    """Return the zone's 640 subfaults, 20 km along strike by 10 km down dip.

    Subfault `a * DOWN + d` is cell a along strike from the south-east end
    and d down dip from the trench.
    """
    with SLAB.open(newline="") as file:
        return [
            Subfault(
                lon=float(row["lon"]),
                lat=float(row["lat"]),
                depth=float(row["depth_m"]),
                strike=STRIKE,
                dip=float(row["dip"]),
                rake=RAKE,
                length=CELL_LENGTH,
                width=CELL_WIDTH,
                slip=0.0,
            )
            for row in csv.DictReader(file)
        ]


def read_zone_greens(path: Path) -> Greens:
    """Read the zone's saved Green's functions, refusing another geometry's."""
    unit = read_greens(path)
    if not unit.computed_for(zone()):
        raise ValueError(
            f"{path} holds the records of another zone geometry;"
            " delete it and run again to recompute it"
        )
    return unit


def scenarios() -> list[Scenario]:
    """Return every rupture: each size at each section and each 10 km step."""
    return [
        Scenario(size, first, row)
        for size in SIZES
        for first in range(SECTIONS - size.sections + 1)
        for row in range(DOWN - size.rows + 1)
    ]
