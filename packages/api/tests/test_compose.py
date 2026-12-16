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
    "BACKUP_IMAGE": "ghcr.io/example/tsdhn-backup:v1",
    "BACKUP_REPOSITORY": "s3:https://backup.example.org/bucket",
    "BACKUP_PASSWORD": "x",
    "BACKUP_S3_ACCESS_KEY": "x",
    "BACKUP_S3_SECRET_KEY": "x",
    "POSTGRES_PASSWORD": "x",
    "COMPUTE_API_TOKEN": "x",
    "COMPUTE_PRODUCER_PASSWORD": "x",
    "COMPUTE_WORKER_PASSWORD": "x",
    "COMPUTE_PURGER_PASSWORD": "x",
    "TUNNEL_TOKEN": "x",
    "TSDHN_S3_ACCESS_KEY": "access",
    "TSDHN_S3_SECRET_KEY": "secret",
}

WORKER_ENV = {
    "API_IMAGE": "ghcr.io/example/tsdhn-api:v1",
    "TSDHN_WORKER_API_URL": "https://example.org/api/worker",
}


def _config(
    tmp_path: Path,
    env: dict[str, str],
    *files: str,
    query: tuple[str, ...] = ("--format", "json"),
) -> subprocess.CompletedProcess[str]:
    env_file = tmp_path / "test.env"
    env_file.write_text("".join(f"{k}={v}\n" for k, v in env.items()), encoding="utf-8")
    command = ["docker", "compose", "--env-file", str(env_file)]
    for name in files:
        command += ["-f", str(DEPLOY / name)]
    return subprocess.run(  # noqa: S603
        [*command, "config", *query],
        capture_output=True,
        text=True,
        check=False,
    )


def _services(
    tmp_path: Path, env: dict[str, str], *files: str
) -> dict[str, dict[str, Any]]:
    result = _config(tmp_path, env, *files)
    assert result.returncode == 0, result.stderr
    services: dict[str, dict[str, Any]] = json.loads(result.stdout)["services"]
    return services


def test_an_external_store_removes_the_bundled_storage_and_every_wait_for_it(
    tmp_path: Path,
) -> None:
    env = {**MAIN_ENV, "TSDHN_S3_ENDPOINT": "acct.r2.cloudflarestorage.com"}

    services = _services(
        tmp_path, env, "compose.prod.yml", "compose.external-storage.yml"
    )

    assert "storage" not in services
    for service in services.values():
        assert "storage" not in service.get("depends_on", {})


@pytest.mark.parametrize(
    "overlays", [(), ("compose.external-storage.yml",)], ids=["bundled", "external"]
)
def test_the_production_stack_publishes_no_port(
    tmp_path: Path, overlays: tuple[str, ...]
) -> None:
    env = {**MAIN_ENV, "TSDHN_S3_ENDPOINT": "acct.r2.cloudflarestorage.com"}

    services = _services(tmp_path, env, "compose.prod.yml", *overlays)

    assert [name for name, service in services.items() if service.get("ports")] == []


def test_a_change_to_the_client_rules_recreates_postgres(tmp_path: Path) -> None:
    # Compose recreates a container when the service hash changes; a running
    # postgres keeps the pg_hba file it was created with.
    def rendered(compose: Path) -> tuple[str, str]:
        rules = json.loads(_config(tmp_path, MAIN_ENV, str(compose)).stdout)
        digest = _config(tmp_path, MAIN_ENV, str(compose), query=("--hash", "postgres"))
        assert digest.returncode == 0, digest.stderr
        return rules["configs"]["pg_hba"]["content"], digest.stdout

    original = DEPLOY / "compose.prod.yml"
    changed = tmp_path / "compose.prod.yml"
    changed.write_text(
        original.read_text(encoding="utf-8").replace(
            "samenet scram-sha-256", "samenet md5", 1
        ),
        encoding="utf-8",
    )

    rules, digest = rendered(original)
    changed_rules, changed_digest = rendered(changed)

    assert changed_rules != rules, "the edit must reach the rules postgres reads"
    assert changed_digest != digest


@pytest.mark.parametrize(
    ("env", "files", "api_url"),
    [
        (WORKER_ENV, ("compose.worker.yml",), "https://example.org/api/worker"),
        (
            {**MAIN_ENV, "TSDHN_SITE_URL": "https://example.org"},
            ("compose.prod.yml", "compose.external-storage.yml"),
            "https://example.org/api/worker/",
        ),
    ],
    ids=["worker-host", "main-host"],
)
def test_every_worker_runs_remote_with_no_database_or_bucket_credential(
    tmp_path: Path, env: dict[str, str], files: tuple[str, ...], api_url: str
) -> None:
    services = _services(tmp_path, env, *files)

    worker = services["worker"]["environment"]
    assert worker["TSDHN_WORKER_MODE"] == "remote"
    assert worker["TSDHN_WORKER_API_URL"] == api_url
    held = [n for n in worker if n.startswith(("COMPUTE_", "TSDHN_S3_", "POSTGRES"))]
    assert held == []


@pytest.mark.parametrize("missing", sorted(set(WORKER_ENV)))
def test_the_worker_host_stops_and_names_a_missing_value(
    tmp_path: Path, missing: str
) -> None:
    env = {k: v for k, v in WORKER_ENV.items() if k != missing}

    result = _config(tmp_path, env, "compose.worker.yml")

    assert result.returncode != 0
    assert missing in result.stderr
