"""How the worker process configures and shuts down its rqueue Worker."""

import asyncio
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import pytest
from rqueue import Worker

from api import worker as worker_module
from api.core import db
from tsdhn.forecast import BATHYMETRY
from tsdhn.runtime import REQUIRED_MODEL_FILES

worker_any: Any = worker_module


@pytest.fixture(autouse=True)
def _model_dir(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    for name in (*REQUIRED_MODEL_FILES, BATHYMETRY):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_bytes(b"")
    monkeypatch.setenv("TSDHN_MODEL_DIR", str(tmp_path))


class _Pool:
    async def fetchval(self, _query: str) -> int:
        return 1


async def _open_pool(**_kwargs: Any) -> object:
    return _Pool()


async def _do_nothing() -> None:
    return None


def _stub_runtime(monkeypatch: pytest.MonkeyPatch, worker: type) -> None:
    monkeypatch.setattr(worker_any, "Worker", worker)
    monkeypatch.setattr(worker_any, "build_queue", lambda _pool: object())
    monkeypatch.setattr(worker_any, "register_tasks", lambda queue: queue)
    monkeypatch.setattr(db, "open_pool", _open_pool)
    monkeypatch.setattr(db, "close_pool", _do_nothing)
    monkeypatch.setattr(db, "runtime_dsn", lambda *_args: "postgresql://test")


def test_the_worker_builds_a_real_rqueue_worker_from_its_settings() -> None:
    """rqueue ships no types, so only a real construction catches a removed option."""
    built = worker_module.build_worker(_Pool())  # type: ignore[arg-type]

    assert isinstance(built, Worker)


def test_main_exits_the_process_instead_of_joining_abandoned_threads(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """CPython joins non-daemon executor threads at exit, so `main()` hard-exits."""
    calls: list[Any] = []

    def fake_run(coro: Any) -> None:
        coro.close()
        calls.append("run")

    def fake_exit(code: int) -> None:
        calls.append(("exit", code))

    monkeypatch.setattr(worker_any.asyncio, "run", fake_run)
    monkeypatch.setattr(os, "_exit", fake_exit)

    worker_module.main()

    assert calls == ["run", ("exit", 0)]


def test_main_logs_an_unreachable_database_in_one_line_and_exits_1(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    exits: list[int] = []

    def fake_run(coro: Any) -> None:
        coro.close()
        raise worker_module.DatabaseUnreachable("cannot reach the database at h:5432")

    monkeypatch.setattr(worker_any.asyncio, "run", fake_run)
    monkeypatch.setattr(os, "_exit", exits.append)

    with caplog.at_level("ERROR"):
        worker_module.main()

    [record] = caplog.records
    assert record.getMessage() == "cannot reach the database at h:5432"
    assert record.exc_info is None
    assert exits == [1]


async def _run_worker_recording_maintenance(
    monkeypatch: pytest.MonkeyPatch, *, retention: bool
) -> list[str]:
    started: list[str] = []

    class _Worker:
        def __init__(self, _queue: Any, **_kwargs: Any) -> None:
            return None

        def stop(self) -> None:
            return None

        async def run(self) -> None:
            await asyncio.sleep(0)

    def recorder(name: str) -> Any:
        async def run_pass(*_args: Any, **_kwargs: Any) -> None:
            started.append(name)

        return run_pass

    @asynccontextmanager
    async def purge_pool() -> AsyncIterator[object]:
        started.append("purger pool")
        yield object()

    monkeypatch.setattr(worker_any, "RETENTION_ENABLED", retention)
    monkeypatch.setattr(worker_any, "OUTPUT_RETENTION_DAYS", 90)
    monkeypatch.setattr(worker_any, "Admin", lambda *_args, **_kwargs: object())
    monkeypatch.setattr(worker_any, "ensure_output_bucket", _do_nothing)
    monkeypatch.setattr(worker_any, "purge_pool", purge_pool)
    for name in ("sweep", "reconcile", "purge", "expiry"):
        monkeypatch.setattr(worker_any, f"run_periodic_{name}", recorder(name))
    _stub_runtime(monkeypatch, _Worker)

    await asyncio.wait_for(worker_module.run(), timeout=10)
    return started


@pytest.mark.asyncio
async def test_a_worker_with_retention_off_runs_neither_retention_pass(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    started = await _run_worker_recording_maintenance(monkeypatch, retention=False)

    assert sorted(started) == ["reconcile", "sweep"]


@pytest.mark.asyncio
async def test_a_worker_with_retention_on_runs_both_retention_passes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    started = await _run_worker_recording_maintenance(monkeypatch, retention=True)

    assert sorted(started) == ["expiry", "purge", "purger pool", "reconcile", "sweep"]


@pytest.mark.asyncio
async def test_a_worker_that_cannot_reach_the_database_exits_naming_the_address(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A worker host behind a closed port gets one line, not a connect traceback."""
    monkeypatch.setattr(
        db, "runtime_dsn", lambda *_args: "postgresql://w:hunter2@127.0.0.1:1/tsdhn"
    )

    with pytest.raises(worker_module.DatabaseUnreachable) as raised:
        await asyncio.wait_for(worker_module.run(), timeout=10)

    message = str(raised.value)
    assert "cannot reach the database at 127.0.0.1:1" in message
    assert "hunter2" not in message
    assert raised.value.__cause__ is None
    assert not db.is_pool_open()


@pytest.mark.parametrize(
    ("mode", "api_url"),
    [
        pytest.param("remote", "", id="remote-without-api-url"),
        pytest.param("hybrid", "https://api.test/api/v1/worker", id="unknown-mode"),
    ],
)
def test_a_worker_whose_settings_cannot_work_refuses_to_start(
    mode: str, api_url: str
) -> None:
    with pytest.raises(worker_module.ConfigurationError):
        worker_module.entry_for(mode, api_url)
