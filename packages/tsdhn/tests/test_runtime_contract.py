from pathlib import Path

import pytest

from tsdhn.runtime import (
    REQUIRED_MODEL_FILES,
    RuntimeContext,
)
from tsdhn.utils.file_utils import prepare_work_dir


def _create_model_dir(root: Path) -> Path:
    model_dir = root / "model"
    model_dir.mkdir()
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


def test_prepare_work_dir_empties_a_previous_job(tmp_path: Path) -> None:
    work_dir = tmp_path / "work"
    work_dir.mkdir()
    (work_dir / "old.txt").write_text("old job\n", encoding="utf-8")

    prepare_work_dir(work_dir)

    assert work_dir.is_dir()
    assert list(work_dir.iterdir()) == []


def test_prepare_work_dir_keeps_a_resumed_job(tmp_path: Path) -> None:
    work_dir = tmp_path / "work"
    work_dir.mkdir()
    (work_dir / "old.txt").write_text("old job\n", encoding="utf-8")

    prepare_work_dir(work_dir, resume=True)

    assert (work_dir / "old.txt").is_file()
