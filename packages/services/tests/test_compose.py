"""The simulation host's Compose file, rendered by `docker compose config`."""

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

COMPOSE = Path(__file__).resolve().parents[3] / "deploy" / "compose.prod.yml"

pytestmark = pytest.mark.skipif(
    shutil.which("docker") is None, reason="needs the docker CLI"
)

ENV = {
    "API_IMAGE": "ghcr.io/example/tsdhn-api:v1",
    "COMPUTE_API_TOKEN": "service-token",
}


def _config(tmp_path: Path, env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    env_file = tmp_path / "test.env"
    env_file.write_text("".join(f"{k}={v}\n" for k, v in env.items()), encoding="utf-8")
    return subprocess.run(  # noqa: S603
        [  # noqa: S607
            "docker",
            "compose",
            "--env-file",
            str(env_file),
            "-f",
            str(COMPOSE),
            "config",
            "--format",
            "json",
        ],
        capture_output=True,
        text=True,
        check=False,
    )


def _services(tmp_path: Path, env: dict[str, str]) -> dict[str, dict[str, Any]]:
    result = _config(tmp_path, env)
    assert result.returncode == 0, result.stderr
    services: dict[str, dict[str, Any]] = json.loads(result.stdout)["services"]
    return services


def test_the_worker_reaches_the_site_and_holds_no_service_token(
    tmp_path: Path,
) -> None:
    services = _services(tmp_path, {**ENV, "TSDHN_SITE_URL": "https://example.org"})

    worker = services["worker"]["environment"]
    assert worker["TSDHN_WORKER_API_URL"] == "https://example.org/api/worker/"
    assert "COMPUTE_API_TOKEN" not in worker


def test_the_simulation_host_publishes_no_port(tmp_path: Path) -> None:
    services = _services(tmp_path, ENV)

    assert sorted(services) == ["floods", "quakes", "worker"]
    assert [name for name, service in services.items() if service.get("ports")] == []


def test_floods_run_apart_from_forecasts_as_the_same_worker(tmp_path: Path) -> None:
    services = _services(tmp_path, ENV)
    worker, floods = services["worker"], services["floods"]

    assert "TSDHN_WORKER_KINDS" not in worker["environment"]
    assert floods["environment"]["TSDHN_WORKER_KINDS"] == "flood"
    assert floods["volumes"] == worker["volumes"]
    # The worker spends the enrollment code; a second start with it would fail.
    assert floods["depends_on"]["worker"]["condition"] == "service_healthy"


@pytest.mark.parametrize("missing", sorted(ENV))
def test_the_host_stops_and_names_a_missing_value(tmp_path: Path, missing: str) -> None:
    result = _config(tmp_path, {k: v for k, v in ENV.items() if k != missing})

    assert result.returncode != 0
    assert missing in result.stderr
