#!/usr/bin/env bash
set -euo pipefail

# Start the local compute stack and wait for the API to answer.
cd "$(dirname "$0")/.."

if [ ! -e .env ]; then
    mise run init:env
fi

. scripts/dev-engine.sh
config_dir="$(mktemp -d "${TMPDIR:-/tmp}/tsdhn-dev.XXXXXX")"
docker_config="$config_dir/docker"
buildx_config="$config_dir/buildx"
trap 'rm -rf "$config_dir"' EXIT
mkdir -p "$docker_config" "$buildx_config"
DOCKER_CONFIG="$docker_config" BUILDX_CONFIG="$buildx_config" \
docker compose up -d --build

for _ in $(seq 1 60); do
    if curl -fsS http://localhost:8000/api/v1/health >/dev/null 2>&1; then
        echo "API docs: http://localhost:8000/api-docs"
        echo "Storage console: http://localhost:9001"
        echo "Start the web app with: mise run dev:web"
        exit 0
    fi
    sleep 2
done

echo "The local stack did not become healthy within 120 seconds." >&2
DOCKER_CONFIG="$docker_config" docker compose ps >&2 || true
exit 1
