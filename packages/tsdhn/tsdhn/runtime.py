import hashlib
import os
from collections.abc import Iterable
from dataclasses import dataclass
from importlib.metadata import version
from pathlib import Path
from typing import Any

__all__ = [
    "REQUIRED_MODEL_FILES",
    "RuntimeContext",
    "missing_model_files",
    "resolve_model_dir",
    "validate_model_dir",
]

REQUIRED_MODEL_FILES: tuple[str, ...] = (
    "pacifico.mat",
    "maper1.mat",
    "mecfoc.dat",
    "tidal.dat",
    "bathy/grid_a.grd",
    "bathy/xa.dat",
    "bathy/ya.dat",
    "ttt_mundo/cortado.i2",
)


@dataclass(frozen=True)
class RuntimeContext:
    model_dir: Path
    model_version: str

    @classmethod
    def resolve(
        cls,
        model_dir: Path | None = None,
        *,
        model_version: str | None = None,
    ) -> RuntimeContext:
        resolved_model_dir, resolved_model_version = resolve_model_dir(
            model_dir=model_dir,
            model_version=model_version,
        )
        return cls(model_dir=resolved_model_dir, model_version=resolved_model_version)

    def provenance(self, names: Iterable[str]) -> dict[str, Any]:
        """The model version and the sha256 of each model file in `names`.

        A job lists the files it can read, so its result names the data it
        came from even on a worker whose model directory was not installed
        from a release.
        """
        return {
            "model_version": self.model_version,
            "data": {name: _sha256(self.model_dir / name) for name in sorted(names)},
        }


def _sha256(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def resolve_model_dir(
    *,
    model_dir: Path | None = None,
    model_version: str | None = None,
) -> tuple[Path, str]:
    resolved_version = model_version or version("tsdhn")
    if model_dir is not None:
        return validate_model_dir(model_dir.resolve()), resolved_version
    if value := os.environ.get("TSDHN_MODEL_DIR"):
        return validate_model_dir(Path(value).resolve()), resolved_version

    from tsdhn.assets import ModelStore

    dataset = ModelStore().resolve_installed(resolved_version)
    if dataset is not None:
        return dataset.path, dataset.version

    raise RuntimeError(
        "TSDHN model assets are not installed. "
        f"Run: tsdhn assets install --model-version {resolved_version}"
    )


def missing_model_files(
    path: Path, names: tuple[str, ...] = REQUIRED_MODEL_FILES
) -> list[str]:
    return [name for name in names if not readable(path / name)]


def readable(path: Path) -> bool:
    return path.is_file() and os.access(path, os.R_OK)


def validate_model_dir(path: Path) -> Path:
    if missing := missing_model_files(path):
        raise RuntimeError(
            f"Invalid TSDHN model directory '{path}'. Missing: {', '.join(missing)}"
        )
    return path
