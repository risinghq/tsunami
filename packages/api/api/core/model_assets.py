"""Fail a process at start when the model assets it needs are not installed."""

from tsdhn.forecast import BATHYMETRY
from tsdhn.runtime import RuntimeContext, missing_model_files

__all__ = ["require_model_assets"]


def require_model_assets() -> None:
    """Exit with the engine's own message instead of failing on the first job.

    The service runs both models, so it also needs the forecast bathymetry that
    the model bundle leaves out.
    """
    try:
        runtime = RuntimeContext.resolve()
    except RuntimeError as error:
        raise SystemExit(f"error: {error}") from error
    if missing_model_files(runtime.model_dir, (BATHYMETRY,)):
        raise SystemExit(
            f"error: Forecast bathymetry missing or unreadable: "
            f"{runtime.model_dir / BATHYMETRY}"
        )
