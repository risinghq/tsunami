import os
from dataclasses import dataclass
from importlib.metadata import version
from pathlib import Path

__all__ = [
    "REQUIRED_MODEL_DIRS",
    "REQUIRED_MODEL_FILES",
    "RuntimeContext",
    "resolve_model_dir",
    "validate_model_dir",
]

REQUIRED_MODEL_DIRS: tuple[str, ...] = ("bathy", "ttt_mundo")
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


def validate_model_dir(path: Path) -> Path:
    missing_dirs = [
        dirname for dirname in REQUIRED_MODEL_DIRS if not (path / dirname).is_dir()
    ]
    missing_files = [
        filename for filename in REQUIRED_MODEL_FILES if not (path / filename).is_file()
    ]
    if missing_dirs or missing_files:
        missing = [f"{dirname}/" for dirname in missing_dirs] + missing_files
        raise RuntimeError(
            f"Invalid TSDHN model directory '{path}'. Missing: {', '.join(missing)}"
        )
    return path
