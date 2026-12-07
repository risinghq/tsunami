#!/usr/bin/env bash
# Deploy one master commit to the production host. docs/deploy.md, "Deploy from
# CI", describes the trigger and the rollback.
#
# Run as the owner of the checkout. The images are the ones the release
# workflow promoted for this commit as `sha-<short>`; the env file is pinned to
# their digests. A failure after the switch restores the previous env file and
# checkout. Migrations are not reversed: the dump taken before the switch is
# the way back for the database.
set -euo pipefail

ENV_FILE=/etc/tsdhn/prod.env
REGISTRY=ghcr.io/risinghq
IMAGES=(api web backup)
DUMPS="$HOME/backups/tsdhn"
KEEP_DUMPS=20

die() {
	echo "deploy: $*" >&2
	exit 1
}

compose() {
	sudo -n docker compose --env-file "$ENV_FILE" -f deploy/compose.prod.yml "$@"
}

env_value() {
	sudo -n sed -n "s/^$1=//p" "$ENV_FILE" | tail -n 1
}

# Prints the digest reference of the promoted image NAME for commit SHORT.
pull_pinned() {
	local name=$1 short=$2 ref="$REGISTRY/tsdhn-$1:sha-$2"
	sudo -n docker pull --quiet "$ref" >/dev/null
	sudo -n docker image inspect --format '{{range .RepoDigests}}{{println .}}{{end}}' "$ref" |
		grep -m 1 "^$REGISTRY/tsdhn-$name@sha256:" ||
		die "$ref has no registry digest"
}

dump_database() {
	local file="$DUMPS/tsdhn-prod-pre-$1.dump"
	install -d -m 700 "$DUMPS"
	# The dump holds the users' password hashes.
	(umask 077 && compose exec -T postgres pg_dump -U tsdhn -Fc tsdhn >"$file.partial")
	mv "$file.partial" "$file"
	echo "dumped the database to $file"
	find "$DUMPS" -name 'tsdhn-prod-pre-*.dump' -printf '%T@ %p\n' | sort -rn |
		tail -n +$((KEEP_DUMPS + 1)) | cut -d ' ' -f 2- | xargs -r rm --
}

set_env() {
	sudo -n sed -i "s|^$1=.*|$1=$2|" "$ENV_FILE"
	[[ $(env_value "$1") == "$2" ]] || die "$ENV_FILE has no $1 line"
}

check_site() {
	local port origin
	port=$(env_value TSDHN_WEB_PORT)
	origin=$(env_value ORIGIN)
	curl -fsS --retry 10 --retry-delay 3 --retry-all-errors -o /dev/null \
		"http://127.0.0.1:${port:-3000}/health"
	curl -fsS --retry 10 --retry-delay 3 --retry-all-errors -o /dev/null "$origin/login"
	echo "$origin answers"
}

# The EXIT trap after the switch: any failure, including die, lands here.
rollback() {
	local status=$?
	trap - EXIT
	((status != 0)) || return 0
	echo "deploy: failed; restoring $previous" >&2
	sudo -n cp -p "$ENV_FILE.previous" "$ENV_FILE"
	git checkout --quiet --detach "$previous"
	compose up -d --wait --wait-timeout 600 --remove-orphans || true
	exit 1
}

main() {
	local sha=${1:-} short name
	[[ $sha =~ ^[0-9a-f]{40}$ ]] || die "usage: deploy.sh <full commit sha>"
	cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/.."

	git fetch --quiet origin master
	git merge-base --is-ancestor "$sha" origin/master || die "$sha is not on master"
	[[ -z $(git status --porcelain --untracked-files=no) ]] || die "the checkout has local changes"
	previous=$(git rev-parse HEAD)
	if [[ $previous != "$sha" ]] && git merge-base --is-ancestor "$sha" "$previous"; then
		echo "this host already runs $previous, which contains $sha"
		return
	fi

	short=${sha::7}
	declare -A pinned
	for name in "${IMAGES[@]}"; do
		pinned[$name]=$(pull_pinned "$name" "$short")
	done
	dump_database "$short"
	sudo -n cp -p "$ENV_FILE" "$ENV_FILE.previous"

	trap rollback EXIT
	git checkout --quiet --detach "$sha"
	for name in "${IMAGES[@]}"; do
		set_env "${name^^}_IMAGE" "${pinned[$name]}"
	done
	compose up -d --wait --wait-timeout 600 --remove-orphans
	check_site
	trap - EXIT
	echo "deployed $sha"
}

main "$@"
