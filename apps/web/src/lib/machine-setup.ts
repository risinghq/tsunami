/**
 * The command that turns a machine with Docker into a worker that keeps itself current. It starts
 * a supervisor, which pulls the newest master build, runs it and repeats when it exits. The worker
 * finishes its jobs and exits when a claim names a newer release, so an update interrupts none.
 *
 * Only the supervisor, Docker's own client image, holds the Docker socket.
 */

const WORKER_IMAGE = "ghcr.io/risinghq/tsdhn-api:master";
/** Pinned to 28, whose client still negotiates with older Docker engines. */
const SUPERVISOR_IMAGE = "docker:28-cli";
const SOURCE_LABEL = "org.opencontainers.image.source=https://github.com/risinghq/tsunami";
const LOG_LIMIT = "--log-opt max-size=10m --log-opt max-file=3";
/** Settings the supervisor hands on. `docker run -e NAME` skips one that is not set. */
const SETTINGS = [
  "TSDHN_WORKER_API_URL",
  "TSDHN_ENROLLMENT_CODE",
  "TSDHN_WORKER_NAME",
  "TSDHN_WORKER_KINDS",
  "TSDHN_WORKER_CONCURRENCY",
  "TSDHN_NUMBA_THREADS",
];

/** PowerShell drops double quotes inside an argument, so the script has none. */
const SUPERVISE = [
  "while true",
  `do docker pull -q ${WORKER_IMAGE}`,
  "docker stop tsdhn-worker",
  "docker rm -f tsdhn-worker",
  `docker image prune -f --filter label=${SOURCE_LABEL}`,
  [
    `docker run --rm --name tsdhn-worker ${LOG_LIMIT} -e TSDHN_WORKER_EXIT_ON_UPDATE=1`,
    ...SETTINGS.map((name) => `-e ${name}`),
    `-v tsdhn-credential:/var/lib/tsdhn -v tsdhn-jobs:/var/tmp/jobs ${WORKER_IMAGE}`,
  ].join(" "),
  "sleep 60",
  "done",
].join("; ");

/** Removes the machine's worker, its token and its files, so a new code can enroll it again. */
export const REMOVE_COMMAND =
  "docker rm -f tsdhn-updater; docker stop tsdhn-worker; docker rm -f tsdhn-worker; " +
  "docker volume rm -f tsdhn-credential tsdhn-jobs";
export const PAUSE_COMMAND = "docker stop tsdhn-updater; docker stop tsdhn-worker";
export const RESUME_COMMAND = "docker start tsdhn-updater";

/**
 * The install command for a new `code`, which the first start trades for a token kept in the
 * credential volume. It replaces whatever worker the machine ran before.
 *
 * It stays on one line because bash and PowerShell share no continuation character. Both expand
 * `"$(hostname)"`, so the same text runs on Linux and on Windows with Docker Desktop.
 */
export function setupCommand(code: string, origin: string): string {
  return [
    `${REMOVE_COMMAND}; docker run -d --name tsdhn-updater --init --restart unless-stopped`,
    LOG_LIMIT,
    `-e TSDHN_WORKER_API_URL=${new URL("/api/worker", origin).href}`,
    `-e TSDHN_ENROLLMENT_CODE=${code}`,
    '-e TSDHN_WORKER_NAME="$(hostname)"',
    `-v /var/run/docker.sock:/var/run/docker.sock ${SUPERVISOR_IMAGE}`,
    `sh -c '${SUPERVISE}'`,
  ].join(" ");
}
