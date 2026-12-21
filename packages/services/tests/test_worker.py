"""How the worker process starts and ends."""

from pathlib import Path
from typing import Any

import pytest

from tsdhn.forecast import BATHYMETRY
from tsdhn.runtime import REQUIRED_MODEL_FILES
from tsdhn_services.worker import main as worker_module

API_URL = "https://site.test/api/worker"


@pytest.fixture(autouse=True)
def _model_dir(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    for name in (*REQUIRED_MODEL_FILES, BATHYMETRY):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_bytes(b"")
    monkeypatch.setenv("TSDHN_MODEL_DIR", str(tmp_path))


@pytest.fixture
def served(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    calls: list[dict[str, Any]] = []

    async def serve(_http: Any, **kwargs: Any) -> None:
        calls.append(kwargs)

    monkeypatch.setattr(worker_module, "serve", serve)
    return calls


def test_the_environment_reaches_the_claim_loops(
    served: list[dict[str, Any]],
) -> None:
    code = worker_module.start(
        {
            "TSDHN_WORKER_API_URL": API_URL,
            "TSDHN_WORKER_KINDS": "wave, wave",
            "TSDHN_WORKER_CONCURRENCY": "2",
            "TSDHN_WORKER_EXIT_ON_UPDATE": "1",
        }
    )

    assert code == 0
    [call] = served
    assert call["kinds"] == ("wave",)
    assert call["concurrency"] == 2
    assert call["exit_on_update"] is True
    assert call["heartbeat_file"] is None


@pytest.mark.parametrize(
    ("env", "named"),
    [
        pytest.param({}, ["TSDHN_WORKER_API_URL"], id="no-api-url"),
        # Read as the default, a typo would leave every flood in the queue unclaimed.
        pytest.param(
            {"TSDHN_WORKER_API_URL": API_URL, "TSDHN_WORKER_KINDS": "flod"},
            ["TSDHN_WORKER_KINDS"],
            id="mistyped-kind",
        ),
        pytest.param(
            {
                "TSDHN_WORKER_KINDS": "wave",
                "TSDHN_WORKER_CONCURRENCY": "0",
                "TSDHN_NUMBA_THREADS": "many",
            },
            [
                "TSDHN_WORKER_API_URL",
                "TSDHN_WORKER_CONCURRENCY",
                "TSDHN_NUMBA_THREADS",
            ],
            id="every-bad-setting-at-once",
        ),
    ],
)
def test_bad_settings_stop_the_worker_before_it_claims(
    served: list[dict[str, Any]],
    capsys: pytest.CaptureFixture[str],
    env: dict[str, str],
    named: list[str],
) -> None:
    assert worker_module.start(env) == 1

    assert served == []
    stderr = capsys.readouterr().err
    assert stderr.startswith("error: ")
    for key in named:
        assert key in stderr
