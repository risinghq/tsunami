import contextlib
import os
import shutil
from collections.abc import Iterator
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from tsdhn.pipeline.types import ProcessingStep


@contextlib.contextmanager
def atomic_write(path: Path) -> Iterator[Path]:
    """Yield a sibling temp path; rename it onto `path` only on clean exit.

    A killed writer must not leave a truncated file that passes the existence
    check used by resume and skip logic. `os.replace` is atomic on POSIX, so
    readers see the old file, no file, or the complete new file.
    """
    tmp_path = path.parent / f"{path.name}.tmp"
    try:
        yield tmp_path
    except BaseException:
        tmp_path.unlink(missing_ok=True)
        raise
    else:
        os.replace(tmp_path, path)


def validate_outputs(work_dir: Path, step: ProcessingStep) -> None:
    """Raise if any of `step`'s declared outputs is absent from `work_dir`."""
    missing = [name for name in step.outputs if not (work_dir / name).exists()]
    if missing:
        raise FileNotFoundError(
            f"Step '{step.name}' did not produce: {', '.join(missing)}"
        )


def prepare_work_dir(work_dir: Path, *, resume: bool = False) -> None:
    """Create an empty work_dir, or keep the existing one when `resume` is true."""
    if work_dir.exists() and not resume:
        shutil.rmtree(work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)


def sanitize_for_log(value: str) -> str:
    """Log values cannot contain control characters that could forge entries."""
    if value is None:
        return "None"

    value_str = str(value)

    sanitized = value_str.replace("\n", "\\n").replace("\r", "\\r")

    # Log fields are capped so malicious ids cannot flood API logs.
    max_length = 100
    if len(sanitized) > max_length:
        sanitized = sanitized[:max_length] + "..."

    return sanitized
