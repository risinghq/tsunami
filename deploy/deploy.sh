#!/usr/bin/env bash
# Deploy one master commit to the simulation host. docs/deploy.md, "Deploys",
# describes the layout, the trigger and the rollback.
#
# Runs as tsdhn-deploy from its own clone, whose HEAD is the deployed commit.
# The image is the one the release workflow promoted for this commit as
# `sha-<short>`; images.env pins it by digest. A failure after the switch
# restores the previous images.env and checkout. The host keeps no user data,
# so a rollback has nothing else to restore.
set -euo pipefail

ROOT=${TSDHN_ROOT:-/srv/tsdhn}
REPO="$ROOT/repo"
IMAGES_FILE="$ROOT/images.env"
# pull-deploy reads this status as "retry on the next run".
BUSY=75
REGISTRY=ghcr.io/risinghq
IMAGES=(api)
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

# Removes the commit images that neither images.env nor its previous copy pins.
# Nothing else on the host deletes them, and each is over 1 GB.
remove_old_images() {
	local name pinned ref
	for name in "${IMAGES[@]}"; do
		docker image ls --digests \
			--format '{{.Repository}}@{{.Digest}} {{.Repository}}:{{.Tag}}' \
			"$REGISTRY/tsdhn-$name" |
			while read -r pinned ref; do
				[[ $ref == *:sha-* ]] || continue
				grep -qsF "$pinned" "$IMAGES_FILE" "$IMAGES_FILE.previous" ||
					docker image rm "$ref" >/dev/null
			done
	done
}

# The EXIT trap after the switch: any failure, including die, lands here.
rollback() {
	local status=$?
	trap - EXIT
	((status != 0)) || return 0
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
	rm -f "$IMAGES_FILE.previous"
	if [[ -f $IMAGES_FILE ]]; then
		cp "$IMAGES_FILE" "$IMAGES_FILE.previous"
	fi

	trap rollback EXIT
	git checkout --quiet --detach "$sha"
	for name in "${IMAGES[@]}"; do
		echo "${name^^}_IMAGE=${pinned[$name]}"
	done >"$IMAGES_FILE.next"
	mv "$IMAGES_FILE.next" "$IMAGES_FILE"
	compose up -d --wait --wait-timeout 600 --remove-orphans
	trap - EXIT
	echo "deployed $sha"
	remove_old_images || echo "deploy: some old images were not removed" >&2
}

# The checkout replaces this file mid-run; exit before bash reads past main.
main "$@"
exit
