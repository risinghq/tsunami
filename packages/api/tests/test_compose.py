"""The production Compose files, rendered by `docker compose config`."""

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

DEPLOY = Path(__file__).resolve().parents[3] / "deploy"

pytestmark = pytest.mark.skipif(
    shutil.which("docker") is None, reason="needs the docker CLI"
)

MAIN_ENV = {
    "API_IMAGE": "ghcr.io/example/tsdhn-api:v1",
    "COMPUTE_API_TOKEN": "service-token",
}

WORKER_ENV = {
    "API_IMAGE": "ghcr.io/example/tsdhn-api:v1",
    "TSDHN_WORKER_API_URL": "https://example.org/api/worker",
}


def _config(
    tmp_path: Path, env: dict[str, str], compose: str
) -> subprocess.CompletedProcess[str]:
    env_file = tmp_path / "test.env"
    env_file.write_text("".join(f"{k}={v}\n" for k, v in env.items()), encoding="utf-8")
    return subprocess.run(  # noqa: S603
        [  # noqa: S607
            "docker",
            "compose",
            "--env-file",
            str(env_file),
            "-f",
            str(DEPLOY / compose),
            "config",
            "--format",
            "json",
        ],
        capture_output=True,
        text=True,
        check=False,
    )


def _services(
    tmp_path: Path, env: dict[str, str], compose: str
) -> dict[str, dict[str, Any]]:
    result = _config(tmp_path, env, compose)
    assert result.returncode == 0, result.stderr
    services: dict[str, dict[str, Any]] = json.loads(result.stdout)["services"]
    return services


@pytest.mark.parametrize(
    ("env", "compose", "api_url"),
    [
        (WORKER_ENV, "compose.worker.yml", "https://example.org/api/worker"),
        (
            {**MAIN_ENV, "TSDHN_SITE_URL": "https://example.org"},
            "compose.prod.yml",
            "https://example.org/api/worker/",
        ),
    ],
    ids=["worker-host", "simulation-host"],
)
def test_the_worker_reaches_the_site_and_holds_no_service_token(
    tmp_path: Path, env: dict[str, str], compose: str, api_url: str
) -> None:
    services = _services(tmp_path, env, compose)

    worker = services["worker"]["environment"]
    assert worker["TSDHN_WORKER_API_URL"] == api_url
    assert "COMPUTE_API_TOKEN" not in worker


def test_the_simulation_host_publishes_no_port(tmp_path: Path) -> None:
    services = _services(tmp_path, MAIN_ENV, "compose.prod.yml")

    assert sorted(services) == ["floods", "quakes", "worker"]
    assert [name for name, service in services.items() if service.get("ports")] == []


def test_floods_run_apart_from_forecasts_as_the_same_worker(tmp_path: Path) -> None:
    services = _services(tmp_path, MAIN_ENV, "compose.prod.yml")
    worker, floods = services["worker"], services["floods"]

    assert "TSDHN_WORKER_FLOODS" not in worker["environment"]
    assert floods["environment"]["TSDHN_WORKER_FLOODS"] == "only"
    assert floods["volumes"] == worker["volumes"]
    # The worker spends the enrollment code; a second start with it would fail.
    assert floods["depends_on"]["worker"]["condition"] == "service_healthy"


@pytest.mark.parametrize(
    ("env", "compose", "missing"),
    [
        *((WORKER_ENV, "compose.worker.yml", name) for name in sorted(WORKER_ENV)),
        *((MAIN_ENV, "compose.prod.yml", name) for name in sorted(MAIN_ENV)),
    ],
)
def test_a_host_stops_and_names_a_missing_value(
    tmp_path: Path, env: dict[str, str], compose: str, missing: str
) -> None:
    result = _config(tmp_path, {k: v for k, v in env.items() if k != missing}, compose)

    assert result.returncode != 0
    assert missing in result.stderr
