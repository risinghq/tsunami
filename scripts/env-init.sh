#!/usr/bin/env bash
# Create an env file from .env.example with a random service token.
# Usage: scripts/env-init.sh [path]   (default: .env in the current directory)
set -euo pipefail

if [ "$#" -gt 1 ] || [[ "${1:-}" == -* ]]; then
    echo "usage: $0 [path]" >&2
    exit 2
fi
target="${1:-.env}"
example="$(dirname "${BASH_SOURCE[0]}")/../.env.example"

if [ -e "$target" ] || [ -L "$target" ]; then
    echo "Refusing to overwrite existing $target" >&2
    exit 1
fi

umask 077
tmp_file="$(mktemp "$target.XXXXXX")"
trap 'rm -f "$tmp_file"' EXIT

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
