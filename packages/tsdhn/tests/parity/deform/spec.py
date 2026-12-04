"""Compare the Python Okada port with the compiled Fortran output.

The Fortran writes an F9.3 grid; the Python uplift holds the same millimetre
rounding in memory. The explicit tolerance accounts for float32 rounding and
the 0.001 output quantization.
"""

from pathlib import Path
from typing import Any

import numpy as np

from tsdhn.deform import uplift
from tsdhn.fault_plane import FaultPlane, Window
from tsdhn_parity import (
    Case,
    FortranBinaryAdapter,
    OnCheckpoint,
    PythonCallableAdapter,
    Tolerance,
    UnitSpec,
    read_fixed_width_grid,
)

_ALASKA_1964_WINDOW = {
    "IDS": 1032,
    "IDE": 1249,
    "JDS": 1872,
    "JDE": 2056,
}

CASES = [
    Case(
        id="alaska_1964",
        params={
            "I0": 1180,
            "J0": 1988,
            "D0": 11.965752308065987,  # slip (m), using the legacy rigidity
            "L0": 575439.9373371573,  # length (m)
            "W0": 144543.97707459278,  # width (m)
            "TH": 247.0,  # strike / azimuth (deg)
            "DL": 18.0,  # dip (deg)
            "RD": 90.0,  # rake (degrees)
            "HH": 5000.0,  # depth to top of fault (m)
            **_ALASKA_1964_WINDOW,
        },
    ),
    Case(
        id="alaska_1964_rd45",
        params={
            "I0": 1180,
            "J0": 1988,
            "D0": 11.965752308065987,
            "L0": 575439.9373371573,
            "W0": 144543.97707459278,
            "TH": 247.0,
            "DL": 18.0,
            "RD": 45.0,  # covers a different strike-slip/dip-slip split
            "HH": 5000.0,
            **_ALASKA_1964_WINDOW,
        },
    ),
]

_READ_GRID = read_fixed_width_grid(9)  # Legacy deformation grids use F9.3 fields.


def _prepare(case: Case, working_dir: Path) -> None:
    p = case.params
    (working_dir / "pfalla.inp").write_text(
        f"{p['I0']} {p['J0']} {p['D0']} {p['L0']} {p['W0']} "
        f"{p['TH']} {p['DL']} {p['RD']} {p['HH']}\n"
    )
    (working_dir / "xyo.dat").write_text(
        f"{p['IDS']} {p['IDE']} {p['JDS']} {p['JDE']}\n"
    )


LEGACY = FortranBinaryAdapter(
    executable="deform",
    checkpoints=("deform_a.grd",),
    prepare=_prepare,
    read_checkpoint=_READ_GRID,
)


def _run(on_checkpoint: OnCheckpoint, **kwargs: Any) -> None:
    p = kwargs
    plane = FaultPlane(
        i0=p["I0"],
        j0=p["J0"],
        slip_m=p["D0"],
        length_m=p["L0"],
        width_m=p["W0"],
        strike=p["TH"],
        dip=p["DL"],
        rake=p["RD"],
        top_depth_m=p["HH"],
        window=Window(ids=p["IDS"], ide=p["IDE"], jds=p["JDS"], jde=p["JDE"]),
    )
    on_checkpoint("deform_a.grd", uplift(plane).astype(np.float64))


SPEC = UnitSpec(
    id="deform",
    cases=CASES,
    legacy=LEGACY,
    python=PythonCallableAdapter(fn=_run, result_checkpoint=None),
    tolerances={"deform_a.grd": Tolerance(atol=0.02)},
)
