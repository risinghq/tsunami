from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

type StepFunction = Callable[[Path, Path], None]


@dataclass(frozen=True)
class ProcessingStep:
    """One unit of the simulation pipeline.

    The runner takes the job's work_dir and the model directory. It reads model
    inputs from the model directory and writes only under work_dir. `outputs`
    are paths relative to work_dir; they are checked after the step and
    included in the completion marker used by resumed runs.
    """

    name: str
    outputs: tuple[str, ...]
    runner: StepFunction

    def run(self, work_dir: Path, model_dir: Path) -> None:
        self.runner(work_dir, model_dir)
