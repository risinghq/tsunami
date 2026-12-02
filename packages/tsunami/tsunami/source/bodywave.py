"""Read a slip model inverted by bodywave.

bodywave (github.com/totallynotdavid/bodywave) inverts teleseismic body waves
for slip on one plane. Its event file's `[slip]` table lays out the cells and
its `fort.37` report gives each cell's moment and rake. A cell's position is
along strike and down dip, in kilometres from the hypocentre cell, which sits
under the epicentre at depth `h0`.
"""

import math
import re
import tomllib
from pathlib import Path
from typing import Any

from tsunami.source.geo import displace
from tsunami.source.subfault import Subfault

# fort.37 gives cell moments in units of 1e18 N m.
_MOMENT_UNIT = 1e18


def read_bodywave(event: Path, report: Path) -> list[Subfault]:
    """Return one subfault per cell of a bodywave slip inversion.

    `event` is the event TOML that ran the inversion and `report` its
    `fort.37`. Slip is the cell's moment over its area and the rigidity of the
    source layer at `h0`, the rigidity bodywave used.
    """
    with event.open("rb") as file:
        config = tomllib.load(file)
    slip = config["slip"]
    h0 = 1e3 * float(slip.get("h0", config["depth"]))
    with (event.parent / config["structure"]).open("rb") as file:
        layers = tomllib.load(file)["source"]
    rigidity = _rigidity(layers, h0)

    strike, dip = float(slip["strike"]), float(slip["dip"])
    length = 1e3 * float(slip["strike_axis"]["spacing"])
    width = 1e3 * float(slip["dip_axis"]["spacing"])
    lon0, lat0 = float(config["longitude"]), float(config["latitude"])
    sin_strike, cos_strike = (
        math.sin(math.radians(strike)),
        math.cos(math.radians(strike)),
    )

    subfaults = []
    for x, y, moment, rake in _cells(report.read_text()):
        along, down = 1e3 * x, 1e3 * y
        horizontal = down * math.cos(math.radians(dip))
        # The dip direction is the strike turned 90 degrees clockwise.
        east = along * sin_strike + horizontal * cos_strike
        north = along * cos_strike - horizontal * sin_strike
        lon, lat = displace(lon0, lat0, east, north)
        subfaults.append(
            Subfault(
                lon=lon,
                lat=lat,
                depth=h0 + down * math.sin(math.radians(dip)),
                strike=strike,
                dip=dip,
                rake=rake,
                length=length,
                width=width,
                slip=moment * _MOMENT_UNIT / (rigidity * length * width),
            )
        )
    return subfaults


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
