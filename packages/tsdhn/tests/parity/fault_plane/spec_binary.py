"""Compare fault-plane calculations with the compiled Fortran output.

The executable is the reference for dislocation and for the full
`pfalla.inp`, `xyo.dat`, and `meca.dat` step outputs. The MATLAB spec covers
only the geometry intermediates that share the same convention.
"""

from collections.abc import Mapping
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np

from tsdhn.calculator import TsunamiCalculator
from tsdhn.domain import EarthquakeInput
from tsdhn.legacy.fault_plane import Hypocentre, fault_plane
from tsdhn.legacy.render.meca import meca_spec
from tsdhn_parity import (
    Case,
    FortranBinaryAdapter,
    OnCheckpoint,
    PythonCallableAdapter,
    UnitSpec,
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
            "origin": "1964-03-28T03:36:00Z",
        },
    ),
]


def _write_hypo_dat(working_dir: Path, params: Mapping[str, Any]) -> None:
    (working_dir / "hypo.dat").write_text(
        "\n".join(
            [
                f"{datetime.fromisoformat(str(params['origin'])):%H%M}",
                f"{params['lon0']:.2f}",
                f"{params['lat0']:.2f}",
                f"{params['h']:.0f}",
                f"{params['Mw']:.1f}",
            ]
        )
    )


# fault_plane.f90 opens these model files relative to its working directory.
FORTRAN_INPUTS = ("mecfoc.dat", "bathy/xa.dat", "bathy/ya.dat")


def _prepare(case: Case, working_dir: Path) -> None:
    for name in FORTRAN_INPUTS:
        (working_dir / name).parent.mkdir(parents=True, exist_ok=True)
        (working_dir / name).symlink_to(MODEL_DIR / name)
    _write_hypo_dat(working_dir, case.params)


def _read_slip(path: Path) -> np.ndarray:
    # List-directed Fortran output may wrap. Read whitespace-separated tokens.
    tokens = path.read_text().split()
    return np.asarray(float(tokens[2]))


def _run(on_checkpoint: OnCheckpoint, **kwargs: Any) -> None:
    calculator = TsunamiCalculator(MODEL_DIR)
    response = calculator.calculate_earthquake_parameters(EarthquakeInput(**kwargs))
    on_checkpoint("pfalla.inp", np.asarray(response.dislocation))


SPEC = UnitSpec(
    id="fault_plane_binary",
    cases=CASES,
    legacy=FortranBinaryAdapter(
        executable="fault_plane",
        checkpoints=("pfalla.inp",),
        prepare=_prepare,
        read_checkpoint=_read_slip,
    ),
    python=PythonCallableAdapter(fn=_run, result_checkpoint=None),
)


_STEP_CHECKPOINTS = ("pfalla.inp", "xyo.dat", "meca.dat")


def _read_fault_plane_checkpoint(path: Path) -> np.ndarray:
    # List-directed Fortran output may wrap. Read whitespace-separated tokens.
    tokens = path.read_text().split()
    if path.name == "pfalla.inp":
        return np.asarray([float(t) for t in tokens[:9]])
    if path.name == "xyo.dat":
        return np.asarray([float(t) for t in tokens[:4]])
    if path.name == "meca.dat":
        return np.asarray([float(t) for t in tokens[:7]])
    raise ValueError(f"no checkpoint reader for {path.name}")


def _run_step(on_checkpoint: OnCheckpoint, **kwargs: Any) -> None:
    source = Hypocentre.of(EarthquakeInput(**kwargs))
    plane = fault_plane(source, MODEL_DIR)
    w = plane.window
    meca = meca_spec(source, plane)
    # Each array lists its values in the order the Fortran file holds them.
    on_checkpoint(
        "pfalla.inp",
        np.asarray(
            [
                plane.i0,
                plane.j0,
                plane.slip_m,
                plane.length_m,
                plane.width_m,
                plane.strike,
                plane.dip,
                plane.rake,
                plane.top_depth_m,
            ],
            dtype=np.float64,
        ),
    )
    on_checkpoint("xyo.dat", np.asarray([w.ids, w.ide, w.jds, w.jde], dtype=np.float64))
    on_checkpoint(
        "meca.dat",
        np.asarray(
            [
                meca["longitude"],
                meca["latitude"],
                meca["depth"],
                meca["strike"],
                meca["dip"],
                meca["rake"],
                meca["magnitude"],
            ]
        ),
    )


STEP_SPEC = UnitSpec(
    id="fault_plane_step",
    cases=CASES,
    legacy=FortranBinaryAdapter(
        executable="fault_plane",
        checkpoints=_STEP_CHECKPOINTS,
        prepare=_prepare,
        read_checkpoint=_read_fault_plane_checkpoint,
    ),
    python=PythonCallableAdapter(fn=_run_step, result_checkpoint=None),
)
