#!/usr/bin/env bash
# Create an env file from .env.example with a random value for every secret.
# Usage: scripts/env-init.sh [path]   (default: .env in the current directory)
#
# With --worker, write the env file of a worker host instead, from the main
# host's file. Run it on the main host and copy the result to the worker host.
# Usage: scripts/env-init.sh --worker [--from MAIN_ENV] [--images IMAGES_ENV] [path]
#   MAIN_ENV defaults to /etc/tsdhn/prod.env, IMAGES_ENV to
#   /srv/tsdhn/images.env and path to worker.env.
set -euo pipefail

usage="usage: $0 [path] | $0 --worker [--from MAIN_ENV] [--images IMAGES_ENV] [path]"
worker=0
source_env=/etc/tsdhn/prod.env
images_env=/srv/tsdhn/images.env
args=()
while [ $# -gt 0 ]; do
    case "$1" in
        --worker) worker=1; shift ;;
        --from) source_env="${2:?--from needs a path}"; shift 2 ;;
        --images) images_env="${2:?--images needs a path}"; shift 2 ;;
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
    if [ ! -r "$source_env" ]; then
        echo "Cannot read $source_env; pass --from" >&2
        exit 1
    fi
    if [ ! -r "$images_env" ]; then
        echo "Cannot read $images_env; pass --images" >&2
        exit 1
    fi

    value() {
        sed -n "s/^$1=//p" "$source_env" | tail -n 1
    }
    # Worker hosts pull the release the main host runs.
    api_image="$(sed -n 's/^API_IMAGE=//p' "$images_env" | tail -n 1)"
    if [ -z "$api_image" ]; then
        echo "$images_env has no API_IMAGE; deploy the main host first" >&2
        exit 1
    fi
    # A worker host reaches the API through the public site, so it needs the
    # site's address and no credential of the main host.
    origin="$(value ORIGIN)"
    if [ -z "$origin" ]; then
        echo "Set ORIGIN in $source_env first: it is the public URL of the site" >&2
        exit 1
    fi

    {
        echo "# Worker host. Written by scripts/env-init.sh --worker."
        echo "# Paste an enrollment code from the admin page before the first start."
        echo "# Set TSDHN_WORKER_CONCURRENCY and TSDHN_NUMBA_THREADS for this host."
        echo "API_IMAGE=$api_image"
        echo "TSDHN_WORKER_API_URL=${origin%/}/api/worker"
        echo "TSDHN_ENROLLMENT_CODE="
        echo "TSDHN_WORKER_CONCURRENCY=1"
        echo "TSDHN_NUMBA_THREADS="
    } > "$tmp_file"

    chmod 600 "$tmp_file"
    mv "$tmp_file" "$target"
    trap - EXIT
    echo "Created $target from $source_env (mode 600)."
    exit 0
fi

secrets=" COMPUTE_API_TOKEN BETTER_AUTH_SECRET POSTGRES_PASSWORD APP_DB_PASSWORD \
COMPUTE_PRODUCER_PASSWORD COMPUTE_WORKER_PASSWORD COMPUTE_PURGER_PASSWORD \
TSDHN_S3_ACCESS_KEY TSDHN_S3_SECRET_KEY BACKUP_PASSWORD "

while IFS= read -r line; do
    name="${line%%=*}"
    if [ "$line" = "$name=" ] && [[ "$secrets" == *" $name "* ]]; then
        case "$name" in
            TSDHN_S3_ACCESS_KEY) line="$name=$(openssl rand -hex 10)" ;;
            TSDHN_S3_SECRET_KEY) line="$name=$(openssl rand -hex 20)" ;;
            *) line="$name=$(openssl rand -hex 32)" ;;
        esac
    fi
    printf '%s\n' "$line"
done < "$example" > "$tmp_file"

chmod 600 "$tmp_file"
mv "$tmp_file" "$target"
trap - EXIT
echo "Created $target with generated secrets (mode 600)."
