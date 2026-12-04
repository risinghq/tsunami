import contextlib
import os
import shutil
from collections.abc import Iterator
from pathlib import Path


@contextlib.contextmanager
def atomic_write(path: Path) -> Iterator[Path]:
    """Yield a sibling temp path; rename it onto `path` only on clean exit.

    A killed writer must not leave a truncated checkpoint for the next run to
    resume from. `os.replace` is atomic on POSIX, so readers see the old file,
    no file, or the complete new file.
    """
    tmp_path = path.parent / f"{path.name}.tmp"
    try:
        yield tmp_path
    except BaseException:
        tmp_path.unlink(missing_ok=True)
        raise
    else:
        os.replace(tmp_path, path)


def prepare_work_dir(work_dir: Path, *, resume: bool = False) -> None:
    """Create an empty work_dir, or keep the existing one when `resume` is true."""
    if work_dir.exists() and not resume:
        shutil.rmtree(work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)
