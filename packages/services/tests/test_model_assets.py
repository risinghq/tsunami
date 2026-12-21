import subprocess
import sys
from pathlib import Path

import pytest

from tsdhn.coasts import load_coasts
from tsdhn.forecast import BATHYMETRY
from tsdhn.runtime import REQUIRED_MODEL_FILES
from tsdhn_services.worker.model_assets import require_model_assets

MODULES = ["tsdhn_services.worker.main"]


def start(module: str, model_dir: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603
        [sys.executable, "-m", module],
        env={
            "TSDHN_MODEL_DIR": str(model_dir),
            "TSDHN_WORKER_API_URL": "https://site.test/api/worker",
            "PATH": "",
        },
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


def test_a_complete_model_directory_passes(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    root = model_dir(tmp_path, (*REQUIRED_MODEL_FILES, BATHYMETRY))
    monkeypatch.setenv("TSDHN_MODEL_DIR", str(root))

    require_model_assets(floods=False)


def test_a_worker_that_takes_floods_needs_every_coast(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    first, *rest = (coast.file for coast in load_coasts().values())
    root = model_dir(tmp_path, (*REQUIRED_MODEL_FILES, BATHYMETRY, *rest))
    monkeypatch.setenv("TSDHN_MODEL_DIR", str(root))

    with pytest.raises(SystemExit, match=first):
        require_model_assets(floods=True)

    model_dir(root, (first,))
    require_model_assets(floods=True)


def test_the_check_names_the_missing_forecast_bathymetry(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    root = model_dir(tmp_path, REQUIRED_MODEL_FILES)
    monkeypatch.setenv("TSDHN_MODEL_DIR", str(root))

    with pytest.raises(SystemExit, match=str(root / BATHYMETRY)):
        require_model_assets(floods=False)
