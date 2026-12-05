"""Read finite-fault models in the SRCMOD `.fsp` format.

USGS finite-fault products publish `complete_inversion.fsp` in this format and
SRCMOD (Mai and Thingbaijam 2014) archives published models in it. Header
lines start with `%`, and data rows give each subfault's centre. The reader takes
column positions from the header row that names them, because the set of
columns differs between files.
"""

import re
from pathlib import Path

from tsunami.source.subfault import Subfault

_NUMBER = r"([-+]?\d+(?:\.\d*)?(?:[eE][-+]?\d+)?)"


def read_fsp(path: Path) -> list[Subfault]:
    """Return the subfaults of every segment in an `.fsp` file."""
    header: dict[str, float] = {}
    columns: list[str] = []
    slip_scale = 1.0
    subfaults: list[Subfault] = []

    for line in path.read_text().splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith("%"):
            text = stripped.lstrip("%").strip()
            if (unit := re.search(r"SLIP in (cm|m)\b", text)) is not None:
                slip_scale = 0.01 if unit.group(1) == "cm" else 1.0
            names = text.split()
            if names[:2] == ["LAT", "LON"]:
                columns = names
            else:
                _read_fields(text, header)
            continue
        if not columns:
            raise ValueError(f"{path}: a data row comes before the column header")
        values = dict(zip(columns, map(float, stripped.split()), strict=False))
        subfaults.append(_subfault(values, header, slip_scale))

    if not subfaults:
        raise ValueError(f"{path}: no subfaults")
    return subfaults


def _read_fields(text: str, header: dict[str, float]) -> None:
    """Record the `NAME = value` fields a header line sets.

    A segment header's STRIKE and DIP override the event's mechanism, and a
    later Dx or Dz overrides an earlier one, so the last value seen applies.
    """
    for name, value in re.findall(rf"\b(\w+)\s*=\s*{_NUMBER}", text):
        header[name.upper()] = float(value)


def _subfault(
    values: dict[str, float], header: dict[str, float], slip_scale: float
) -> Subfault:
    # A row's own column wins, then a segment's STRIKE over the event's STRK.
    def field(*names: str) -> float:
        for name in names:
            if name in values:
                return values[name]
        for name in names:
            if name in header:
                return header[name]
        raise ValueError(f"the file gives no {names[0]}")

    return Subfault(
        lon=values["LON"],
        lat=values["LAT"],
        depth=1e3 * values["Z"],
        strike=field("STRIKE", "STRK"),
        dip=field("DIP"),
        rake=field("RAKE"),
        length=1e3 * field("DX"),
        width=1e3 * field("DZ"),
        slip=slip_scale * values["SLIP"],
        rupture_time=values.get("TRUP"),
    )
