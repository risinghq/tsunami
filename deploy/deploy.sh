#!/usr/bin/env bash
# Deploy one master commit to the production host. docs/deploy.md, "Deploys",
# describes the layout, the trigger and the rollback.
#
# Runs as tsdhn-deploy from its own clone, whose HEAD is the deployed commit.
# The images are the ones the release workflow promoted for this commit as
# `sha-<short>`; images.env pins them by digest. A failure after the switch
# restores the previous images.env and checkout, unless the new release changed
# the schema. Migrations are not reversed, and the previous release cannot run
# on a schema it does not know: the dump taken before the switch is the way back
# for the database.
set -euo pipefail

ROOT=${TSDHN_ROOT:-/srv/tsdhn}
REPO="$ROOT/repo"
IMAGES_FILE="$ROOT/images.env"
ENV_FILE=${TSDHN_ENV_FILE:-/etc/tsdhn/prod.env}
DUMPS="$ROOT/backups"
KEEP_DUMPS=20
# pull-deploy reads this status as "retry on the next run".
BUSY=75
REGISTRY=ghcr.io/risinghq
IMAGES=(api web backup)
COSIGN=ghcr.io/sigstore/cosign/cosign:v2.4.3@sha256:c77247c92f4dfea851c70555738226498393e34e2f9ca83cb959e51c230e4ad7
# The release workflow signs keylessly as itself, on master or a version tag.
SIGNER='^https://github\.com/risinghq/tsunami/\.github/workflows/release\.yml@refs/(heads/master|tags/v[0-9.]+)$'

die() {
	echo "deploy: $*" >&2
	exit 1
}

compose() {
	"$REPO/deploy/prod-compose" "$@"
}

env_value() {
	sed -n "s/^$1=//p" "$ENV_FILE" | tail -n 1
}

# Prints the digest reference of the promoted image NAME for commit SHORT.
pull_pinned() {
	local name=$1 short=$2 ref="$REGISTRY/tsdhn-$1:sha-$2"
	docker pull --quiet "$ref" >/dev/null
	docker image inspect --format '{{range .RepoDigests}}{{println .}}{{end}}' "$ref" |
		grep -m 1 "^$REGISTRY/tsdhn-$name@sha256:" ||
		die "$ref has no registry digest"
}

# Refuses an image the release workflow did not sign while building commit SHA,
# so a registry write alone cannot put an image into production.
verify_signature() {
	local image=$1 sha=$2 out
	out=$(docker run --rm "$COSIGN" verify \
		--certificate-oidc-issuer https://token.actions.githubusercontent.com \
		--certificate-identity-regexp "$SIGNER" \
		--certificate-github-workflow-sha "$sha" "$image" 2>&1) ||
		die "$image is not signed by the release workflow for $sha: $out"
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

# Prints a digest of the schema, or nothing when the database does not answer.
# pg_dump 18 writes a random \restrict key unless it is given one.
schema_digest() {
	local schema
	schema=$(compose exec -T postgres pg_dump -U tsdhn --schema-only --restrict-key=tsdhn tsdhn) || return 0
	sha256sum <<<"$schema" | cut -d ' ' -f 1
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
	local schema
	schema=$(schema_digest)
	if [[ -n $schema_before && -n $schema && $schema != "$schema_before" ]]; then
		echo "deploy: failed after migrating the schema; $previous cannot run on it, so the stack stays on this release" >&2
		exit 3
	fi
	git -C "$REPO" checkout --quiet --detach "$previous"
	if [[ -f $IMAGES_FILE.previous ]]; then
		echo "deploy: failed; restoring $previous" >&2
		cp "$IMAGES_FILE.previous" "$IMAGES_FILE"
		compose up -d --wait --wait-timeout 600 --remove-orphans || true
	else
		echo "deploy: the first deploy failed; the stack is left as it is" >&2
	fi
	# pull-deploy reads this status as "do not retry this commit".
	exit 3
}

main() {
	local sha=${1:-} short name
	[[ $sha =~ ^[0-9a-f]{40}$ ]] || die "usage: deploy.sh <full commit sha>"
	# Two deploys at once (the timer and a manual run) each roll the other's
	# containers back. The lock lives as long as this process.
	exec 9>>"$ROOT/deploy.lock"
	if ! flock --nonblock 9; then
		echo "deploy: another deploy is running" >&2
		exit "$BUSY"
	fi
	cd "$REPO"

	git fetch --quiet origin master
	git merge-base --is-ancestor "$sha" origin/master || die "$sha is not on master"
	[[ -z $(git status --porcelain --untracked-files=no) ]] || die "$REPO has local changes"
	previous=$(git rev-parse HEAD)
	if [[ -f $IMAGES_FILE && $previous != "$sha" ]] && git merge-base --is-ancestor "$sha" "$previous"; then
		echo "this host already runs $previous, which contains $sha"
		return
	fi

	short=${sha::7}
	declare -A pinned
	for name in "${IMAGES[@]}"; do
		pinned[$name]=$(pull_pinned "$name" "$short")
		verify_signature "${pinned[$name]}" "$sha"
	done
	# Without images.env nothing has run here yet: no database, nothing to restore.
	rm -f "$IMAGES_FILE.previous"
	schema_before=
	if [[ -f $IMAGES_FILE ]]; then
		schema_before=$(schema_digest)
		dump_database "$short"
		cp "$IMAGES_FILE" "$IMAGES_FILE.previous"
	fi

	trap rollback EXIT
	git checkout --quiet --detach "$sha"
	for name in "${IMAGES[@]}"; do
		echo "${name^^}_IMAGE=${pinned[$name]}"
	done >"$IMAGES_FILE.next"
	mv "$IMAGES_FILE.next" "$IMAGES_FILE"
	compose up -d --wait --wait-timeout 600 --remove-orphans
	check_site
	trap - EXIT
	echo "deployed $sha"
}

# The checkout replaces this file mid-run; exit before bash reads past main.
main "$@"
exit
