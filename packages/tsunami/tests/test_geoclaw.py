from pathlib import Path

import numpy as np
import pytest

from tsunami.source import Subfault, deformation, write_dtopo


def _read_like_geoclaw(path: Path) -> tuple[dict[str, float], np.ndarray]:
    # clawpack's DTopography.read for dtopo_type 3: the first token of each of
    # the nine header lines, then loadtxt, one block per time, rows flipped so
    # the first is the southernmost.
    lines = path.read_text().splitlines()
    keys = ("mx", "my", "mt", "xlower", "ylower", "t0", "dx", "dy", "dt")
    fields = [line.split() for line in lines[:9]]
    assert [f[1] for f in fields] == list(keys)
    header = {k: float(f[0]) for k, f in zip(keys, fields, strict=True)}
    mx, my, mt = int(header["mx"]), int(header["my"]), int(header["mt"])
    dz = np.loadtxt(path, skiprows=9).reshape((mt, my, mx))
    return header, np.array([np.flipud(block) for block in dz])


def test_an_okada_uplift_reads_back_as_geoclaw_reads_it(tmp_path: Path) -> None:
    fault = Subfault(
        lon=-76.6,
        lat=-13.4,
        depth=20e3,
        strike=320.0,
        dip=18.0,
        rake=90.0,
        length=120e3,
        width=60e3,
        slip=5.0,
    )
    lon = np.linspace(-78.0, -75.0, 61)
    lat = np.linspace(-15.0, -12.0, 46)
    up = deformation([fault], lon, lat).up

    header, dz = _read_like_geoclaw(write_dtopo(tmp_path / "pisco.tt3", lon, lat, up))

    assert header["mx"] == 61
    assert header["my"] == 46
    assert header["mt"] == 1
    assert header["xlower"] == -78.0
    assert header["ylower"] == -15.0
    assert header["t0"] == 0.0
    assert header["dt"] == 0.0
    assert header["dx"] == pytest.approx(0.05)
    assert header["dy"] == pytest.approx(3.0 / 45)
    # GeoClaw keeps millimetres, and the uplift is at its largest metres.
    assert np.abs(dz[0] - up).max() <= 5e-4
    assert up.max() > 1.0


@pytest.mark.parametrize(
    ("lon", "lat", "shape", "message"),
    [
        pytest.param([0.0, 1.0, 3.0], [0.0, 1.0], (2, 3), "lon", id="uneven"),
        pytest.param([0.0, 1.0], [1.0, 0.0], (2, 2), "lat", id="descending"),
        pytest.param([0.0, 1.0], [0.0, 1.0], (3, 2), "shape", id="shape"),
    ],
)
def test_a_grid_geoclaw_cannot_hold_is_refused(
    tmp_path: Path,
    lon: list[float],
    lat: list[float],
    shape: tuple[int, int],
    message: str,
) -> None:
    with pytest.raises(ValueError, match=message):
        write_dtopo(tmp_path / "x.tt3", np.array(lon), np.array(lat), np.zeros(shape))
