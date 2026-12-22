"""A file that lets a cascade of flood runs continue after its process dies."""

import hashlib
import logging
import os
import time
import zipfile
from collections.abc import Iterable, Sequence
from pathlib import Path

import numpy as np
import numpy.typing as npt

from tsunami.flood.solver import Flood, State
from tsunami.source.geo import Array

logger = logging.getLogger(__name__)

# Bump when the solver, the nesting or the fields of State change the numbers
# a run gives, so an old checkpoint is not continued by new code.
_VERSION = 2


def fingerprint(starts: Iterable[Array | float], dtype: npt.DTypeLike) -> str:
    """Name a cascade by everything it starts from and the precision it steps in."""
    digest = hashlib.sha256(f"{_VERSION} {np.dtype(dtype)}".encode())
    for start in starts:
        values = np.ascontiguousarray(start, dtype=np.float64)
        digest.update(repr(values.shape).encode())
        digest.update(values.tobytes())
    return digest.hexdigest()


class Checkpoint:
    """The state of nested runs at one time, rewritten as they advance.

    every is the wall-clock seconds between two writes.
    """

    def __init__(self, path: Path, every: float = 300.0) -> None:
        self.path = path
        self._every = every
        self._written = time.monotonic()

    def load(self, key: str, shapes: Sequence[tuple[int, int]]) -> list[State] | None:
        """The saved states, or None when no file continues the run named key."""
        if not self.path.is_file():
            return None
        try:
            with np.load(self.path) as data:
                if str(data["key"]) != key:
                    raise ValueError("it is of another run")
                return [State.load(data, f"{i}.", s) for i, s in enumerate(shapes)]
        except (OSError, EOFError, KeyError, ValueError, zipfile.BadZipFile) as error:
            logger.warning(
                "flood checkpoint %s is unusable, starting over: %s", self.path, error
            )
            return None

    def tick(self, key: str, runs: Sequence[Flood]) -> None:
        """Save the runs when the last write is old enough."""
        if time.monotonic() - self._written < self._every:
            return
        self._save(key, runs)
        self._written = time.monotonic()

    def _save(self, key: str, runs: Sequence[Flood]) -> None:
        # A killed writer must not leave half a file where the next run looks.
        partial = self.path.with_name(f"{self.path.name}.tmp")
        fields = {
            f"{i}.{name}": value
            for i, run in enumerate(runs)
            for name, value in run.state().fields().items()
        }
        try:
            with partial.open("wb") as file:
                np.savez(file, allow_pickle=False, key=np.str_(key), **fields)
            os.replace(partial, self.path)
        finally:
            partial.unlink(missing_ok=True)

    def clear(self) -> None:
        self.path.unlink(missing_ok=True)
