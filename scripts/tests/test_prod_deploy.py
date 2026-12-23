"""Run the production deploy entry points with a fake docker on PATH."""

import fcntl
import os
import subprocess
from pathlib import Path

import pytest

DEPLOY = Path(__file__).parents[2] / "deploy"


@pytest.fixture
def host(tmp_path: Path) -> dict[str, str]:
    """A /srv/tsdhn layout whose docker prints its arguments."""
    repo_deploy = tmp_path / "srv" / "repo" / "deploy"
    repo_deploy.mkdir(parents=True)
    (repo_deploy / "compose.prod.yml").write_text("services: {}\n")
    (tmp_path / "srv" / "images.env").write_text("API_IMAGE=x\n")
    (tmp_path / "prod.env").write_text("COMPUTE_API_TOKEN=t\n")
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    docker = bin_dir / "docker"
    docker.write_text('#!/bin/sh\nprintf "%s\\n" "$@"\n')
    docker.chmod(0o755)
    return {
        **os.environ,
        "PATH": f"{bin_dir}:{os.environ['PATH']}",
        "TSDHN_ROOT": str(tmp_path / "srv"),
        "TSDHN_ENV_FILE": str(tmp_path / "prod.env"),
    }


def test_prod_compose_reads_the_settings_then_the_release(
    host: dict[str, str], tmp_path: Path
) -> None:
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()

    result = subprocess.run(
        [DEPLOY / "prod-compose", "ps"],
        env=host,
        cwd=elsewhere,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    words = result.stdout.splitlines()
    env_files = [words[i + 1] for i, w in enumerate(words) if w == "--env-file"]
    assert env_files == [host["TSDHN_ENV_FILE"], f"{host['TSDHN_ROOT']}/images.env"]
    compose_files = [words[i + 1] for i, w in enumerate(words) if w == "-f"]
    assert compose_files == [f"{host['TSDHN_ROOT']}/repo/deploy/compose.prod.yml"]
    assert words[-1] == "ps"


# RELEASED lists the short commits whose images the registry holds; cosign runs
# as `docker run` and fails when COSIGN_FAILS is set. Starting the stack fails
# when UP_FAILS is set, as when a container never turns healthy.
FAKE_DOCKER = """#!/bin/sh
echo "$*" >> "$DOCKER_LOG"
for last; do :; done
case "$*" in
*" up -d "*) [ -z "$UP_FAILS" ] || exit 1 ;;
esac
case "$1 $2" in
"image inspect")
    name=${last##*/}
    echo "ghcr.io/risinghq/${name%%:*}@sha256:$(printf '%064d' 7)" ;;
"image ls") printf '%s' "$LOCAL_IMAGES" ;;
"manifest inspect")
    case " $RELEASED " in *" ${last##*:sha-} "*) ;; *) exit 1 ;; esac ;;
"run --rm")
    [ -z "$COSIGN_FAILS" ] || { echo "no matching signatures"; exit 1; } ;;
esac
"""
GIT = ["git", "-c", "user.name=t", "-c", "user.email=t@example.com"]


def git(cwd: Path, *args: str) -> str:
    out = subprocess.run(
        [*GIT, *args], cwd=cwd, check=True, capture_output=True, text=True
    )
    return out.stdout.strip()


@pytest.fixture
def deploy_host(tmp_path: Path) -> tuple[dict[str, str], Path, list[str]]:
    """A host whose clone runs commit 1 of an origin that has two."""
    origin = tmp_path / "origin"
    (origin / "deploy").mkdir(parents=True)
    git(origin, "init", "-q", "-b", "master")
    for name in ("deploy.sh", "prod-compose", "pull-deploy"):
        (origin / "deploy" / name).write_bytes((DEPLOY / name).read_bytes())
        (origin / "deploy" / name).chmod(0o755)
    (origin / "deploy" / "compose.prod.yml").write_text("services: {}\n")
    shas = []
    for n in (1, 2):
        (origin / "release").write_text(f"{n}\n")
        git(origin, "add", "-A")
        git(origin, "commit", "-q", "-m", f"release {n}")
        shas.append(git(origin, "rev-parse", "HEAD"))
    root = tmp_path / "srv"
    root.mkdir()
    git(tmp_path, "clone", "-q", str(origin), str(root / "repo"))
    git(root / "repo", "checkout", "-q", "--detach", shas[0])
    (root / "images.env").write_text("API_IMAGE=old\n")
    (tmp_path / "prod.env").write_text("COMPUTE_API_TOKEN=t\n")
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "docker").write_text(FAKE_DOCKER)
    (bin_dir / "docker").chmod(0o755)
    env = {
        **os.environ,
        "PATH": f"{bin_dir}:{os.environ['PATH']}",
        "HOME": str(tmp_path),
        "TSDHN_ROOT": str(root),
        "TSDHN_ENV_FILE": str(tmp_path / "prod.env"),
        "DOCKER_LOG": str(tmp_path / "docker.log"),
    }
    return env, root, shas


def deploy(
    env: dict[str, str], root: Path, sha: str
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [root / "repo" / "deploy" / "deploy.sh", sha],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def ups(env: dict[str, str]) -> int:
    log = Path(env["DOCKER_LOG"]).read_text().splitlines()
    return sum(" up -d " in f"{line} " for line in log)


def test_deploy_pins_the_promoted_image_and_moves_the_clone(
    deploy_host: tuple[dict[str, str], Path, list[str]],
) -> None:
    env, root, shas = deploy_host

    result = deploy(env, root, shas[1])

    assert result.returncode == 0, result.stderr
    assert git(root / "repo", "rev-parse", "HEAD") == shas[1]
    pins = (root / "images.env").read_text().splitlines()
    assert len(pins) == 1
    assert pins[0].startswith("API_IMAGE=ghcr.io/risinghq/tsdhn-api@sha256:")
    assert (root / "images.env.previous").read_text() == "API_IMAGE=old\n"
    log = Path(env["DOCKER_LOG"]).read_text()
    assert f"pull --quiet ghcr.io/risinghq/tsdhn-api:sha-{shas[1][:7]}" in log
    assert "--remove-orphans" in log


def test_deploy_keeps_only_the_running_and_the_previous_image(
    deploy_host: tuple[dict[str, str], Path, list[str]],
) -> None:
    env, root, shas = deploy_host
    repo = "ghcr.io/risinghq/tsdhn-api"
    running, previous, older = (f"{repo}@sha256:{n:064d}" for n in (7, 6, 5))
    (root / "images.env").write_text(f"API_IMAGE={previous}\n")
    env["LOCAL_IMAGES"] = (
        f"{running} {repo}:sha-running\n"
        f"{previous} {repo}:sha-previous\n"
        f"{older} {repo}:sha-older\n"
        f"{older} {repo}:master\n"
    )

    result = deploy(env, root, shas[1])

    assert result.returncode == 0, result.stderr
    log = Path(env["DOCKER_LOG"]).read_text().splitlines()
    removed = [line for line in log if line.startswith("image rm")]
    assert removed == [f"image rm {repo}:sha-older"]


def test_deploy_restores_the_previous_release_when_the_stack_fails(
    deploy_host: tuple[dict[str, str], Path, list[str]],
) -> None:
    env, root, shas = deploy_host

    result = deploy({**env, "UP_FAILS": "1"}, root, shas[1])

    assert result.returncode == 3
    assert f"restoring {shas[0]}" in result.stderr
    assert git(root / "repo", "rev-parse", "HEAD") == shas[0]
    assert (root / "images.env").read_text() == "API_IMAGE=old\n"
    assert ups(env) == 2


def test_deploy_does_nothing_for_a_commit_the_host_already_runs(
    deploy_host: tuple[dict[str, str], Path, list[str]],
) -> None:
    env, root, shas = deploy_host
    git(root / "repo", "checkout", "-q", "--detach", shas[1])

    result = deploy(env, root, shas[0])

    assert result.returncode == 0, result.stderr
    assert "already runs" in result.stdout
    assert not Path(env["DOCKER_LOG"]).exists()


def test_deploy_refuses_a_commit_that_is_not_on_master(
    deploy_host: tuple[dict[str, str], Path, list[str]],
) -> None:
    env, root, _ = deploy_host

    result = deploy(env, root, "f" * 40)

    assert result.returncode == 1
    assert git(root / "repo", "rev-parse", "HEAD") != "f" * 40


def test_deploy_refuses_an_image_the_release_workflow_did_not_sign(
    deploy_host: tuple[dict[str, str], Path, list[str]],
) -> None:
    env, root, shas = deploy_host

    result = deploy({**env, "COSIGN_FAILS": "1"}, root, shas[1])

    assert result.returncode == 1
    assert "not signed by the release workflow" in result.stderr
    assert git(root / "repo", "rev-parse", "HEAD") == shas[0]
    assert (root / "images.env").read_text() == "API_IMAGE=old\n"
    assert ups(env) == 0


def pull_deploy(
    env: dict[str, str], root: Path, *released: str
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [root / "repo" / "deploy" / "pull-deploy"],
        env={**env, "RELEASED": " ".join(sha[:7] for sha in released)},
        capture_output=True,
        text=True,
        check=False,
    )


def test_pull_deploy_runs_the_newest_released_commit(
    deploy_host: tuple[dict[str, str], Path, list[str]],
) -> None:
    env, root, shas = deploy_host
    origin = root.parent / "origin"
    (origin / "readme.md").write_text("docs only, no images\n")
    git(origin, "add", "-A")
    git(origin, "commit", "-q", "-m", "docs")

    result = pull_deploy(env, root, shas[1])

    assert result.returncode == 0, result.stderr
    assert git(root / "repo", "rev-parse", "HEAD") == shas[1]


def test_pull_deploy_waits_while_nothing_new_is_released(
    deploy_host: tuple[dict[str, str], Path, list[str]],
) -> None:
    env, root, shas = deploy_host

    result = pull_deploy(env, root)

    assert result.returncode == 0, result.stderr
    assert git(root / "repo", "rev-parse", "HEAD") == shas[0]
    assert "pull --quiet" not in Path(env["DOCKER_LOG"]).read_text()


def test_pull_deploy_does_not_retry_a_release_that_rolled_back(
    deploy_host: tuple[dict[str, str], Path, list[str]],
) -> None:
    env, root, shas = deploy_host
    env = {**env, "UP_FAILS": "1"}

    first = pull_deploy(env, root, shas[1])
    pulls_after_first = Path(env["DOCKER_LOG"]).read_text().count("pull --quiet")
    second = pull_deploy(env, root, shas[1])

    assert first.returncode == 3
    assert (root / "failed").read_text() == f"{shas[1]}\n"
    assert second.returncode == 0, second.stderr
    assert "rolled back before" in second.stderr
    log = Path(env["DOCKER_LOG"]).read_text()
    assert log.count("pull --quiet") == pulls_after_first
    assert git(root / "repo", "rev-parse", "HEAD") == shas[0]


def test_pull_deploy_retries_a_release_that_failed_before_the_switch(
    deploy_host: tuple[dict[str, str], Path, list[str]],
) -> None:
    env, root, shas = deploy_host

    first = pull_deploy({**env, "COSIGN_FAILS": "1"}, root, shas[1])
    second = pull_deploy(env, root, shas[1])

    assert first.returncode == 1
    assert not (root / "failed").exists()
    assert second.returncode == 0, second.stderr
    assert git(root / "repo", "rev-parse", "HEAD") == shas[1]


def test_pull_deploy_leaves_a_running_deploy_alone_and_retries_later(
    deploy_host: tuple[dict[str, str], Path, list[str]],
) -> None:
    env, root, shas = deploy_host

    with (root / "deploy.lock").open("a") as running:
        fcntl.flock(running, fcntl.LOCK_EX)
        busy = pull_deploy(env, root, shas[1])
    after = pull_deploy(env, root, shas[1])

    assert busy.returncode == 0, busy.stderr
    assert "another deploy is running" in busy.stderr
    assert not (root / "failed").exists()
    assert after.returncode == 0, after.stderr
    assert git(root / "repo", "rev-parse", "HEAD") == shas[1]
