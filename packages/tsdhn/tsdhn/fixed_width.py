"""The fixed-width text the legacy stages exchanged and researchers read.

The Fortran programs passed each result to the next stage through a text
file: the hypocentre at two decimals, the deformation and the maximum heights
at three. The stages now pass values in memory and round each one to the
decimals its file held, so every stage computes on what it read before. The
solver's two result files are still written, in their old layouts, for the
researchers who read them.
"""

from pathlib import Path

import numpy as np

__all__ = ["rounded", "rounded_float32", "write_gauges", "write_max_heights"]


def rounded(value: float, decimals: int) -> float:
    """`value` as `%.{decimals}f` prints it and a reader parses it back."""
    return float(format(value, f".{decimals}f"))


def rounded_float32(values: np.ndarray, decimals: int) -> np.ndarray:
    """`rounded` over a float32 array, as float64.

    The result is exact. A float32 times a power of ten up to 10**3 fits in a
    double's 53 bits, `rint` rounds half to even as glibc's printf does on the
    exact binary value, and the division is correctly rounded, so each element
    is the double a parser returns for the printed text. A 3-decimal value
    below 1000 is never within a double's error of a float32 midpoint, so
    casting the result to float32 matches parsing the text as float32.
    """
    if values.dtype != np.float32:
        raise TypeError(f"expected float32 values, got {values.dtype}")
    if not 0 <= decimals <= 3:
        raise ValueError(f"decimals must be 0..3, got {decimals}")
    scale = 10.0**decimals
    result: np.ndarray = np.rint(values.astype(np.float64) * scale) / scale
    return result


def write_gauges(path: Path, minutes: np.ndarray, gauges: np.ndarray) -> None:
    """Write `green.dat`: per row the minute (F7.1), then each gauge (F7.3)."""
    with path.open("w") as handle:
        for minute, row in zip(minutes, gauges, strict=True):
            handle.write(f"{minute:7.1f}" + "".join(f"{z:7.3f}" for z in row) + "\n")


def write_max_heights(path: Path, zmax: np.ndarray) -> None:
    """Write `zmax_a.grd`: one F8.3 field per cell, one grid row per line."""
    np.savetxt(path, zmax, fmt="%8.3f", delimiter="")
