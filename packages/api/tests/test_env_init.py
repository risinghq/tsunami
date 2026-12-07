import shutil
import stat
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "env-init.sh"

pytestmark = pytest.mark.skipif(
    shutil.which("openssl") is None or shutil.which("bash") is None,
    reason="env-init.sh needs bash and openssl",
)

API_IMAGE = "ghcr.io/example/tsdhn-api@sha256:" + "0" * 64

MAIN_ENV = {
    "ORIGIN": "https://tsunami.example.org/",
    "COMPUTE_WORKER_PASSWORD": "worker-secret",
    "COMPUTE_PURGER_PASSWORD": "purger-secret",
    "COMPUTE_PRODUCER_PASSWORD": "producer-secret",
    "POSTGRES_PASSWORD": "owner-secret",
    "TSDHN_S3_ACCESS_KEY": "access",
    "TSDHN_S3_SECRET_KEY": "secret",
    "TSDHN_S3_BUCKET": "outputs",
}


def _run(*args: str | Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603
        ["bash", str(SCRIPT), *map(str, args)],  # noqa: S607
        capture_output=True,
        text=True,
        check=False,
    )


def _main_env(tmp_path: Path, **overrides: str | None) -> Path:
    values = {**MAIN_ENV, **overrides}
    path = tmp_path / "prod.env"
    path.write_text(
        "".join(f"{k}={v}\n" for k, v in values.items() if v is not None),
        encoding="utf-8",
    )
    return path


def _worker(
    tmp_path: Path, main: Path, image: str | None = API_IMAGE
) -> tuple[subprocess.CompletedProcess[str], Path]:
    images = tmp_path / "images.env"
    images.write_text(f"API_IMAGE={image}\n" if image else "", encoding="utf-8")
    target = tmp_path / "worker.env"
    return _run("--worker", "--from", main, "--images", images, target), target


def _read(path: Path) -> dict[str, str]:
    return dict(
        line.split("=", 1)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line and not line.startswith("#")
    )


def test_worker_env_points_at_the_site_worker_routes(tmp_path: Path) -> None:
    result, target = _worker(tmp_path, _main_env(tmp_path))

    assert result.returncode == 0, result.stderr
    env = _read(target)
    assert env["API_IMAGE"] == API_IMAGE
    assert env["TSDHN_WORKER_API_URL"] == "https://tsunami.example.org/api/worker"
    assert env["TSDHN_ENROLLMENT_CODE"] == ""
    assert stat.S_IMODE(target.stat().st_mode) == 0o600


def test_worker_env_carries_no_credential_of_the_main_host(tmp_path: Path) -> None:
    result, target = _worker(tmp_path, _main_env(tmp_path))

    assert result.returncode == 0, result.stderr
    text = target.read_text(encoding="utf-8")
    for name, value in MAIN_ENV.items():
        if name != "ORIGIN":
            assert value not in text, name


def test_worker_env_stops_without_the_site_address(tmp_path: Path) -> None:
    result, target = _worker(tmp_path, _main_env(tmp_path, ORIGIN=None))

    assert result.returncode != 0
    assert "ORIGIN" in result.stderr
    assert not target.exists()


def test_worker_env_stops_before_the_main_host_runs_a_release(tmp_path: Path) -> None:
    result, target = _worker(tmp_path, _main_env(tmp_path), image=None)

    assert result.returncode != 0
    assert "API_IMAGE" in result.stderr
    assert not target.exists()


def test_env_init_refuses_to_overwrite_an_existing_file(tmp_path: Path) -> None:
    main = _main_env(tmp_path)
    target = tmp_path / "worker.env"
    target.write_text("keep\n", encoding="utf-8")

    result, _ = _worker(tmp_path, main)

    assert result.returncode != 0
    assert target.read_text(encoding="utf-8") == "keep\n"


def test_main_env_gets_a_generated_secret_for_every_password(tmp_path: Path) -> None:
    target = tmp_path / "prod.env"

    result = _run(target)

    assert result.returncode == 0, result.stderr
    env = _read(target)
    for name in (
        "POSTGRES_PASSWORD",
        "COMPUTE_WORKER_PASSWORD",
        "COMPUTE_PURGER_PASSWORD",
        "TSDHN_S3_SECRET_KEY",
    ):
        assert len(env[name]) >= 20
    assert stat.S_IMODE(target.stat().st_mode) == 0o600
