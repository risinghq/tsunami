/**
 * The commands that turn a machine with Docker into a worker. The image is the newest master build
 * that passed its smoke test, so it speaks the protocol of the site that issued the code.
 */

export const WORKER_IMAGE = "ghcr.io/risinghq/tsdhn-api:master";
const CONTAINER = "tsdhn-worker";

/**
 * A `docker run` line for a shell. With a `code`, the first start trades it for a token kept in the
 * credential volume; without one, the container reuses that token.
 *
 * It stays on one line because bash and PowerShell share no continuation character, and both
 * expand `"$(hostname)"`, so the same text runs on Linux and on Windows with Docker Desktop.
 */
export function setupCommand(code: string | null, origin: string): string {
  return [
    `docker run -d --name ${CONTAINER} --restart unless-stopped`,
    `-e TSDHN_WORKER_API_URL=${new URL("/api/worker", origin).href}`,
    ...(code === null ? [] : [`-e TSDHN_ENROLLMENT_CODE=${code}`]),
    '-e TSDHN_WORKER_NAME="$(hostname)"',
    "-v tsdhn-credential:/var/lib/tsdhn",
    "-v tsdhn-jobs:/var/tmp/jobs",
    WORKER_IMAGE,
  ].join(" ");
}

/** Replace an enrolled worker's container with the newest image, keeping its token. */
export function updateCommand(origin: string): string {
  return [
    `docker pull ${WORKER_IMAGE}`,
    `docker rm -f ${CONTAINER}`,
    setupCommand(null, origin),
  ].join("\n");
}
