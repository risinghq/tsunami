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


def _run(*args: str | Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603
        ["bash", str(SCRIPT), *map(str, args)],  # noqa: S607
        capture_output=True,
        text=True,
        check=False,
    )


def _worker(
    tmp_path: Path, *args: str, image: str | None = API_IMAGE
) -> tuple[subprocess.CompletedProcess[str], Path]:
    images = tmp_path / "images.env"
    images.write_text(f"API_IMAGE={image}\n" if image else "", encoding="utf-8")
    target = tmp_path / "worker.env"
    return _run("--worker", "--images", images, *args, target), target


def _read(path: Path) -> dict[str, str]:
    return dict(
        line.split("=", 1)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line and not line.startswith("#")
    )


def test_worker_env_pins_the_release_and_points_at_the_site(tmp_path: Path) -> None:
    result, target = _worker(tmp_path, "--site", "https://tsunami.example.org/")

    assert result.returncode == 0, result.stderr
    env = _read(target)
    assert env["API_IMAGE"] == API_IMAGE
    assert env["TSDHN_WORKER_API_URL"] == "https://tsunami.example.org/api/worker"
    assert env["TSDHN_ENROLLMENT_CODE"] == ""
    assert stat.S_IMODE(target.stat().st_mode) == 0o600


def test_worker_env_stops_before_the_simulation_host_runs_a_release(
    tmp_path: Path,
) -> None:
    result, target = _worker(tmp_path, image=None)

    assert result.returncode != 0
    assert "API_IMAGE" in result.stderr
    assert not target.exists()


def test_env_init_refuses_to_overwrite_an_existing_file(tmp_path: Path) -> None:
    target = tmp_path / "worker.env"
    target.write_text("keep\n", encoding="utf-8")

    result, _ = _worker(tmp_path)

    assert result.returncode != 0
    assert target.read_text(encoding="utf-8") == "keep\n"


def test_main_env_gets_a_generated_service_token(tmp_path: Path) -> None:
    target = tmp_path / "prod.env"

    result = _run(target)

    assert result.returncode == 0, result.stderr
    env = _read(target)
    assert len(env["COMPUTE_API_TOKEN"]) == 64
    assert env["TSDHN_SITE_URL"] == "https://tsunami.rising.sh"
    assert stat.S_IMODE(target.stat().st_mode) == 0o600
