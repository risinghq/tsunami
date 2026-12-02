from pathlib import Path

import numpy as np
import pytest

from tsdhn.pipeline.types import ProcessingStep
from tsdhn.render import ttt_inverso
from tsdhn.runtime import (
    REQUIRED_MODEL_FILES,
    RuntimeContext,
)
from tsdhn.utils.file_utils import (
    WORKSPACE_DIRS,
    WORKSPACE_INPUTS,
    prepare_simulation_workspace,
)
from tsdhn.utils.processing import process_step
from tsdhn_ttt import Bathymetry, write_bathymetry
from tsdhn_ttt.grid import HEADER_SIZE


def _create_model_dir(root: Path) -> Path:
    model_dir = root / "model"
    model_dir.mkdir()
    for dirname in WORKSPACE_DIRS:
        (model_dir / dirname).mkdir()
    for relative_name in REQUIRED_MODEL_FILES:
        path = model_dir / relative_name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"{relative_name}\n", encoding="utf-8")
    return model_dir


def test_runtime_context_reports_missing_managed_model(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("TSDHN_MODEL_DIR", raising=False)
    monkeypatch.setenv("TSDHN_DATA_HOME", str(tmp_path / "missing"))

    with pytest.raises(RuntimeError, match="tsdhn assets install"):
        RuntimeContext.resolve()


def test_runtime_resolves_an_explicit_model_dir(tmp_path: Path) -> None:
    model_dir = _create_model_dir(tmp_path)

    runtime = RuntimeContext.resolve(model_dir=model_dir)

    assert runtime.model_dir == model_dir.resolve()


def test_runtime_resolves_the_model_dir_from_the_environment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    model_dir = _create_model_dir(tmp_path)
    monkeypatch.setenv("TSDHN_MODEL_DIR", str(model_dir))

    assert RuntimeContext.resolve().model_dir == model_dir.resolve()


def test_prepare_simulation_workspace_links_only_required_inputs(
    tmp_path: Path,
) -> None:
    work_dir = tmp_path / "work"
    model_dir = _create_model_dir(tmp_path)

    generated_seed = model_dir / "zfolder" / "green.dat"
    generated_seed.write_text("stale generated output\n", encoding="utf-8")

    work_dir.mkdir()
    (work_dir / "old.txt").write_text("old workspace\n", encoding="utf-8")

    prepare_simulation_workspace(model_dir, work_dir)

    assert not (work_dir / "old.txt").exists()
    for dirname in WORKSPACE_DIRS:
        assert (work_dir / dirname).is_dir()
    for relative_name in WORKSPACE_INPUTS:
        assert (work_dir / relative_name).is_file()

    assert not (work_dir / "zfolder" / "green.dat").exists()


def test_ttt_inverso_starts_the_wavefront_at_the_meca_dat_epicenter(
    tmp_path: Path,
) -> None:
    working_dir = tmp_path / "ttt"
    working_dir.mkdir()
    (tmp_path / "meca.dat").write_text(
        "210.25 -9.50 10 20 30 40 7.5 210 -9 event\n",
        encoding="utf-8",
    )
    # A 4 km deep ocean, 0.1 degree spacing, longitudes 209.0 to 211.9 and
    # latitudes -10.5 to -8.5.
    ocean = Bathymetry(
        x_min=209.0,
        x_max=211.9,
        y_min=-10.5,
        y_max=-8.5,
        node_offset=0,
        depth=np.full((21, 30), -4000.0, dtype=np.float32),
    )
    write_bathymetry(working_dir / "cortado.i2", ocean)

    ttt_inverso.ttt_inverso_python(working_dir)

    output = working_dir / "ttt.b"
    hours = np.fromfile(output, dtype="<f4", offset=HEADER_SIZE).reshape(21, 30)
    assert b"210.25 -9.5 " in output.read_bytes()[:HEADER_SIZE]
    # Row 10 is latitude -9.5; columns 12 and 13 hold 210.2 and 210.3.
    row, column = np.unravel_index(np.argmin(hours), hours.shape)
    assert row == 10
    assert column in {12, 13}
    assert np.isfinite(hours).all()


def test_ttt_inverso_keeps_full_meca_dat_validation(tmp_path: Path) -> None:
    working_dir = tmp_path / "ttt"
    working_dir.mkdir()
    (tmp_path / "meca.dat").write_text("210.25 -9.50\n", encoding="utf-8")

    with pytest.raises(ValueError, match="does not contain exactly 10 values"):
        ttt_inverso.ttt_inverso_python(working_dir)


def test_process_step_runs_a_python_step_and_validates_its_outputs(
    tmp_path: Path,
) -> None:
    work_dir = tmp_path / "work"
    work_dir.mkdir()

    def write_result(working_dir: Path) -> None:
        (working_dir / "ran.txt").write_text("ok\n", encoding="utf-8")

    process_step(
        ProcessingStep(name="hello", outputs=("ran.txt",), runner=write_result),
        work_dir,
    )

    assert (work_dir / "ran.txt").read_text(encoding="utf-8").strip() == "ok"
