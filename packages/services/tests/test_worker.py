"""How the worker process starts and ends."""

import os
import runpy
from pathlib import Path
from typing import Any

import pytest

from tsdhn.forecast import BATHYMETRY
from tsdhn.runtime import REQUIRED_MODEL_FILES
from tsdhn_services.worker import main as worker_module
from tsdhn_services.worker import remote_worker, settings


@pytest.fixture(autouse=True)
def _model_dir(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    for name in (*REQUIRED_MODEL_FILES, BATHYMETRY):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_bytes(b"")
    monkeypatch.setenv("TSDHN_MODEL_DIR", str(tmp_path))


@pytest.mark.parametrize(
    ("api_url", "code"),
    [
        # CPython joins non-daemon executor threads at exit, so `main()` hard-exits.
        pytest.param("https://site.test/api/worker", 0, id="served-then-stopped"),
        pytest.param("", 1, id="no-api-url"),
    ],
)
def test_main_ends_the_process_with_the_exit_code_of_its_settings(
    monkeypatch: pytest.MonkeyPatch, api_url: str, code: int
) -> None:
    served: list[str] = []

    async def serve(*_args: Any, **_kwargs: Any) -> None:
        served.append("served")

    exits: list[int] = []
    monkeypatch.setattr(worker_module, "WORKER_API_URL", api_url)
    monkeypatch.setattr(remote_worker, "serve", serve)
    monkeypatch.setattr(os, "_exit", exits.append)

    worker_module.main()

    assert exits == [code]
    assert served == (["served"] if code == 0 else [])


def test_a_mistyped_job_kind_stops_the_worker(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Read as the default, it would leave every coast flood in the queue unclaimed.
    monkeypatch.setenv("TSDHN_WORKER_KINDS", "flod")

    with pytest.raises(SystemExit, match="use wave, flood or wave,flood"):
        runpy.run_path(settings.__file__)
