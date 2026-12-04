"""Draw report maps with the tidemap binary from the `tidemap` wheel.

tidemap reads a JSON spec and grids stored as 16-bit values beside a JSON
header; see https://github.com/risinghq/tidemap for the spec.
"""

import json
import shutil
import subprocess
import sysconfig
from pathlib import Path
from typing import Any

import numpy as np

NODATA = 65535
_LEVELS = NODATA - 1

Spec = dict[str, Any]


def binary() -> Path:
    """The tidemap installed with this interpreter, else the one on PATH."""
    name = "tidemap.exe" if sysconfig.get_platform().startswith("win") else "tidemap"
    beside = Path(sysconfig.get_path("scripts")) / name
    if beside.is_file():
        return beside
    found = shutil.which("tidemap")
    if found is None:
        msg = "tidemap is not installed; install the tidemap package"
        raise FileNotFoundError(msg)
    return Path(found)


def write_grid(
    stem: Path,
    values: np.ndarray,
    bounds: tuple[float, float, float, float],
    unit: str = "",
) -> None:
    """Write `values` (north row first, NaN for no data) as a tidemap grid.

    `bounds` are the west, east, south and north cell centres. The values are
    spread over the 16-bit range, so a step is (max - min) / 65534.
    """
    finite = values[np.isfinite(values)]
    low = float(finite.min()) if finite.size else 0.0
    high = float(finite.max()) if finite.size else 0.0
    scale = (high - low) / _LEVELS if high > low else 1.0
    raw = np.full(values.shape, NODATA, dtype="<u2")
    mask = np.isfinite(values)
    raw[mask] = np.rint((values[mask] - low) / scale).astype("<u2")
    west, east, south, north = bounds
    header = {
        "west": west,
        "east": east,
        "south": south,
        "north": north,
        "width": int(values.shape[1]),
        "height": int(values.shape[0]),
        "scale": scale,
        "offset": low,
        "nodata": NODATA,
        "unit": unit,
    }
    stem.with_suffix(".u16").write_bytes(raw.tobytes())
    stem.with_suffix(".json").write_text(json.dumps(header))


def render(spec: Spec, spec_path: Path, output: Path) -> None:
    """Save `spec` at `spec_path` and draw it to `output`, by its extension."""
    spec_path.write_text(json.dumps(spec, indent=2))
    result = subprocess.run(
        [str(binary()), "render", str(spec_path), "-o", str(output)],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        msg = f"tidemap failed on {spec_path}: {result.stderr.strip()}"
        raise RuntimeError(msg)


def beachball(meca: dict[str, Any], scale_mm: float, fill: str) -> dict[str, Any]:
    """A beachball layer sized as GMT's `meca -Sa`: `scale_mm` at Mw 5."""
    layer: dict[str, Any] = {
        "kind": "beachball",
        "lon": meca["longitude"],
        "lat": meca["latitude"],
        "strike": meca["strike"],
        "dip": meca["dip"],
        "rake": meca["rake"],
        "size_mm": scale_mm * meca["magnitude"] / 5.0,
        "fill": fill,
    }
    # meca.dat writes 0 0 for a ball drawn on the epicentre.
    if meca["plot_longitude"] or meca["plot_latitude"]:
        layer["at"] = [meca["plot_longitude"], meca["plot_latitude"]]
    return layer
