"""Compare the Python shallow-water solver with the compiled Fortran output.

This test runs the full integration and is marked for explicit parity runs.
The Fortran writes fixed-width files, so the readers below use their declared
column widths; the Python propagation holds the same rounding in memory.
Tolerances account for output quantization and float32 rounding during the
integration.
"""

import shutil
import tempfile
from collections.abc import Callable
from functools import cache
from pathlib import Path
from typing import Any

import numpy as np

from tsdhn.deform import uplift
from tsdhn.domain import EarthquakeInput
from tsdhn.fault_plane import FaultPlane, Hypocentre, fault_plane
from tsdhn.tsunami import propagate
from tsdhn_parity import (
    Case,
    FortranBinaryAdapter,
    OnCheckpoint,
    PythonCallableAdapter,
    Tolerance,
    UnitSpec,
    read_fixed_width_grid,
)

from ..conftest import MODEL_DIR

CASES = [
    Case(
        id="alaska_1964",
        params={
            "Mw": 9.0,
            "h": 12.0,
            "lat0": 56.0,
            "lon0": -156.0,
            "hhmm": "0000",
            "dia": "23",
        },
    ),
]

# The output files use seven-character and eight-character numeric fields.
_READERS: dict[str, Callable[[Path], np.ndarray]] = {
    "green.dat": read_fixed_width_grid(7),
    "zmax_a.grd": read_fixed_width_grid(8),
}

_CHECKPOINTS = ("zfolder/green.dat", "zfolder/zmax_a.grd")


def _read_checkpoint(path: Path) -> np.ndarray:
    return _READERS[path.name](path)


@cache
def _source(
    Mw: float, h: float, lat0: float, lon0: float, hhmm: str, dia: str
) -> tuple[FaultPlane, np.ndarray]:
    """Build each case's fault plane and uplift once for both adapters."""
    data = EarthquakeInput(Mw=Mw, h=h, lat0=lat0, lon0=lon0, hhmm=hhmm, dia=dia)
    plane = fault_plane(Hypocentre.of(data), MODEL_DIR)
    return plane, uplift(plane)


def _prepare(case: Case, working_dir: Path) -> None:
    plane, sea_floor = _source(**case.params)
    w = plane.window
    (working_dir / "bathy").mkdir(parents=True, exist_ok=True)
    (working_dir / "zfolder").mkdir(exist_ok=True)
    shutil.copy2(
        MODEL_DIR / "bathy" / "grid_a.grd", working_dir / "bathy" / "grid_a.grd"
    )
    shutil.copy2(MODEL_DIR / "tidal.dat", working_dir / "tidal.dat")
    # tsunami.f90 reads the uplift and its window in the formats deform.f90
    # and fault_plane.f90 wrote them.
    np.savetxt(working_dir / "deform_a.grd", sea_floor, fmt="%9.3f", delimiter="")
    (working_dir / "xyo.dat").write_text(f"{w.ids} {w.ide} {w.jds} {w.jde}\n")


def _run(on_checkpoint: OnCheckpoint, **kwargs: Any) -> None:
    plane, sea_floor = _source(**kwargs)
    with tempfile.TemporaryDirectory(prefix="tsdhn-parity-tsunami-") as raw_dir:
        waves = propagate(
            plane.window, sea_floor, MODEL_DIR, Path(raw_dir) / "checkpoint.npz"
        )
    on_checkpoint("zfolder/green.dat", np.column_stack([waves.minutes, waves.gauges]))
    on_checkpoint("zfolder/zmax_a.grd", waves.zmax.astype(np.float64))


LEGACY = FortranBinaryAdapter(
    executable="tsunami",
    checkpoints=_CHECKPOINTS,
    prepare=_prepare,
    read_checkpoint=_read_checkpoint,
)

SPEC = UnitSpec(
    id="tsunami",
    cases=CASES,
    legacy=LEGACY,
    python=PythonCallableAdapter(fn=_run, result_checkpoint=None),
    tolerances={
        "zfolder/green.dat": Tolerance(atol=0.002),
        "zfolder/zmax_a.grd": Tolerance(atol=0.02),
    },
)
