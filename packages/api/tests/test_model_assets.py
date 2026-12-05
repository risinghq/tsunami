import subprocess
import sys
from pathlib import Path

import pytest

from tsdhn.forecast import BATHYMETRY
from tsdhn.runtime import REQUIRED_MODEL_FILES

MODULES = ["api.main", "api.worker"]


def start(module: str, model_dir: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603
        [sys.executable, "-m", module],
        env={"TSDHN_MODEL_DIR": str(model_dir), "PATH": ""},
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )


def model_dir(root: Path, names: tuple[str, ...]) -> Path:
    for name in names:
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_bytes(b"")
    return root


@pytest.mark.parametrize("module", MODULES)
def test_process_refuses_to_start_without_model_assets(
    module: str, tmp_path: Path
) -> None:
    result = start(module, tmp_path)

    assert result.returncode != 0
    assert result.stderr.startswith("error: Invalid TSDHN model directory")
    assert str(tmp_path) in result.stderr
    assert "Traceback" not in result.stderr


@pytest.mark.parametrize("module", MODULES)
def test_process_refuses_an_unreadable_bundle_file(module: str, tmp_path: Path) -> None:
    root = model_dir(tmp_path, (*REQUIRED_MODEL_FILES, BATHYMETRY))
    (root / "mecfoc.dat").chmod(0)

    result = start(module, root)

    assert result.returncode != 0
    assert result.stderr.startswith("error: Invalid TSDHN model directory")
    assert "mecfoc.dat" in result.stderr


@pytest.mark.parametrize("module", MODULES)
@pytest.mark.parametrize("unreadable", [False, True])
def test_process_refuses_to_start_without_the_forecast_bathymetry(
    module: str, unreadable: bool, tmp_path: Path
) -> None:
    root = model_dir(tmp_path, REQUIRED_MODEL_FILES)
    if unreadable:
        model_dir(root, (BATHYMETRY,))
        (root / BATHYMETRY).chmod(0)

    result = start(module, root)

    assert result.returncode != 0
    assert result.stderr.startswith("error: Forecast bathymetry missing or unreadable")
    assert str(root / BATHYMETRY) in result.stderr
    assert "Traceback" not in result.stderr
