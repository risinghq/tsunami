"""Read a slip model inverted by bodywave, and lay out the cells of its plane.

bodywave (github.com/totallynotdavid/bodywave) inverts teleseismic body waves
for slip on one plane. Its event file's `[slip]` table lays out the cells and
its `fort.37` report gives each cell's moment and rake. A cell's position is
along strike and down dip, in kilometres from the hypocentre cell, which sits
under the epicentre at depth `h0`.
"""

import math
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from tsunami.source.geo import displace
from tsunami.source.subfault import Subfault

# fort.37 gives cell moments in units of 1e18 N m.
_MOMENT_UNIT = 1e18


@dataclass(frozen=True)
class Plane:
    """The plane of a bodywave event's `[slip]` table.

    Cells are `length` by `width` metres. `strike_count` lie along strike and
    `dip_count` down dip, and the cell at (`strike_reference`,
    `dip_reference`), counted from 1, holds the hypocentre. `rigidity` is
    the source layer's at `h0`, in Pa, which bodywave turns moment into slip
    with.
    """

    lon: float
    lat: float
    h0: float
    strike: float
    dip: float
    length: float
    width: float
    strike_count: int
    dip_count: int
    strike_reference: int
    dip_reference: int
    rigidity: float

    def cell(self, x: float, y: float, rake: float, slip: float) -> Subfault:
        """The subfault centred x km along strike and y km down dip."""
        along, down = 1e3 * x, 1e3 * y
        horizontal = down * math.cos(math.radians(self.dip))
        sin_strike = math.sin(math.radians(self.strike))
        cos_strike = math.cos(math.radians(self.strike))
        # The dip direction is the strike turned 90 degrees clockwise.
        east = along * sin_strike + horizontal * cos_strike
        north = along * cos_strike - horizontal * sin_strike
        lon, lat = displace(self.lon, self.lat, east, north)
        return Subfault(
            lon=lon,
            lat=lat,
            depth=self.h0 + down * math.sin(math.radians(self.dip)),
            strike=self.strike,
            dip=self.dip,
            rake=rake,
            length=self.length,
            width=self.width,
            slip=slip,
        )

    def cells(self, rake: float) -> list[Subfault]:
        """A metre of slip at `rake` on every cell, along strike fastest.

        This is the order of bodywave's subevents within one time window and
        slip direction: along strike, then down dip.
        """
        return [
            self.cell(
                1e-3 * self.length * (i - self.strike_reference),
                1e-3 * self.width * (j - self.dip_reference),
                rake,
                1.0,
            )
            for j in range(1, self.dip_count + 1)
            for i in range(1, self.strike_count + 1)
        ]


def read_plane(event: Path) -> Plane:
    """Read the plane that a bodywave event file's `[slip]` table lays out."""
    with event.open("rb") as file:
        config = tomllib.load(file)
    slip = config["slip"]
    h0 = 1e3 * float(slip.get("h0", config["depth"]))
    with (event.parent / config["structure"]).open("rb") as file:
        layers = tomllib.load(file)["source"]
    along, down = slip["strike_axis"], slip["dip_axis"]
    return Plane(
        lon=float(config["longitude"]),
        lat=float(config["latitude"]),
        h0=h0,
        strike=float(slip["strike"]),
        dip=float(slip["dip"]),
        length=1e3 * float(along["spacing"]),
        width=1e3 * float(down["spacing"]),
        strike_count=int(along["count"]),
        dip_count=int(down["count"]),
        strike_reference=int(along["reference"]),
        dip_reference=int(down["reference"]),
        rigidity=_rigidity(layers, h0),
    )


def read_bodywave(event: Path, report: Path) -> list[Subfault]:
    """Return one subfault per cell of a bodywave slip inversion.

    `event` is the event TOML that ran the inversion and `report` its
    `fort.37`. Slip is the cell's moment over its area and the rigidity of the
    source layer at `h0`, the rigidity bodywave used.
    """
    plane = read_plane(event)
    area = plane.length * plane.width
    return [
        plane.cell(x, y, rake, moment * _MOMENT_UNIT / (plane.rigidity * area))
        for x, y, moment, rake in _cells(report.read_text())
    ]


def _cells(text: str) -> list[tuple[float, float, float, float]]:
    """The rows of the cell table, between ` X   Y   Mo   Rake` and its total."""
    match = re.search(r"^\s*X\s+Y\s+Mo\s+Rake\s*$(.*?)^\s*Mo \[Nm\]", text, re.M | re.S)
    if match is None:
        raise ValueError("the report holds no cell table")
    rows = []
    for line in match.group(1).strip().splitlines():
        x, y, moment, rake = map(float, line.split())
        rows.append((x, y, moment, rake))
    return rows


def _rigidity(layers: list[list[Any]], depth: float) -> float:
    """Rigidity in Pa of the source layer that holds `depth` metres.

    Layers are `[vp, vs, density, thickness]` in km/s, g/cm3 and km, top down,
    and the last is the half-space. A depth on an interface takes the layer
    below, as bodywave's `source_layer` does.
    """
    bottom = 0.0
    for layer in layers[:-1]:
        bottom += 1e3 * float(layer[3])
        if depth < bottom:
            return _layer_rigidity(layer)
    return _layer_rigidity(layers[-1])


def _layer_rigidity(layer: list[Any]) -> float:
    vs, density = 1e3 * float(layer[1]), 1e3 * float(layer[2])
    return density * vs * vs
