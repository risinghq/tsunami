#!/usr/bin/env bash
# Create an env file from .env.example with a random service token.
# Usage: scripts/env-init.sh [path]   (default: .env in the current directory)
#
# With --worker, write the env file of an extra worker host instead, pinned to
# the release the simulation host runs. Run it on that host and copy the result.
# Usage: scripts/env-init.sh --worker [--images IMAGES_ENV] [--site URL] [path]
#   IMAGES_ENV defaults to /srv/tsdhn/images.env, URL to
#   https://tsunami.rising.sh and path to worker.env.
set -euo pipefail

usage="usage: $0 [path] | $0 --worker [--images IMAGES_ENV] [--site URL] [path]"
worker=0
images_env=/srv/tsdhn/images.env
site=https://tsunami.rising.sh
args=()
while [ $# -gt 0 ]; do
    case "$1" in
        --worker) worker=1; shift ;;
        --images) images_env="${2:?--images needs a path}"; shift 2 ;;
        --site) site="${2:?--site needs a URL}"; shift 2 ;;
        -*) echo "$usage" >&2; exit 2 ;;
        *) args+=("$1"); shift ;;
    esac
done
if [ "${#args[@]}" -gt 1 ]; then
    echo "$usage" >&2
    exit 2
fi

if [ "$worker" = 1 ]; then
    target="${args[0]:-worker.env}"
else
    target="${args[0]:-.env}"
fi
example="$(dirname "${BASH_SOURCE[0]}")/../.env.example"

if [ -e "$target" ] || [ -L "$target" ]; then
    echo "Refusing to overwrite existing $target" >&2
    exit 1
fi

umask 077
tmp_file="$(mktemp "$target.XXXXXX")"
trap 'rm -f "$tmp_file"' EXIT

if [ "$worker" = 1 ]; then
    if [ ! -r "$images_env" ]; then
        echo "Cannot read $images_env; pass --images" >&2
        exit 1
    fi
    api_image="$(sed -n 's/^API_IMAGE=//p' "$images_env" | tail -n 1)"
    if [ -z "$api_image" ]; then
        echo "$images_env has no API_IMAGE; deploy the simulation host first" >&2
        exit 1
    fi

    {
        echo "# Worker host. Written by scripts/env-init.sh --worker."
        echo "# Paste an enrollment code from the admin page before the first start."
        echo "# Set TSDHN_WORKER_CONCURRENCY and TSDHN_NUMBA_THREADS for this host."
        echo "API_IMAGE=$api_image"
        echo "TSDHN_WORKER_API_URL=${site%/}/api/worker"
        echo "TSDHN_ENROLLMENT_CODE="
        echo "TSDHN_WORKER_CONCURRENCY=1"
        echo "TSDHN_NUMBA_THREADS="
    } > "$tmp_file"

    chmod 600 "$tmp_file"
    mv "$tmp_file" "$target"
    trap - EXIT
    echo "Created $target for $api_image (mode 600)."
    exit 0
fi

while IFS= read -r line; do
    if [ "$line" = "COMPUTE_API_TOKEN=" ]; then
        line="COMPUTE_API_TOKEN=$(openssl rand -hex 32)"
    fi
    printf '%s\n' "$line"
done < "$example" > "$tmp_file"

chmod 600 "$tmp_file"
mv "$tmp_file" "$target"
trap - EXIT
echo "Created $target with a generated service token (mode 600)."
