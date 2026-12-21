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


def _run(target: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603
        ["bash", str(SCRIPT), str(target)],  # noqa: S607
        capture_output=True,
        text=True,
        check=False,
    )


def test_env_init_refuses_to_overwrite_an_existing_file(tmp_path: Path) -> None:
    target = tmp_path / "prod.env"
    target.write_text("keep\n", encoding="utf-8")

    result = _run(target)

    assert result.returncode != 0
    assert target.read_text(encoding="utf-8") == "keep\n"


def test_the_env_gets_a_generated_service_token(tmp_path: Path) -> None:
    target = tmp_path / "prod.env"

    result = _run(target)

    assert result.returncode == 0, result.stderr
    env = dict(
        line.split("=", 1)
        for line in target.read_text(encoding="utf-8").splitlines()
        if line and not line.startswith("#")
    )
    assert len(env["COMPUTE_API_TOKEN"]) == 64
    assert env["TSDHN_SITE_URL"] == "https://tsunami.rising.sh"
    assert stat.S_IMODE(target.stat().st_mode) == 0o600
