import type { components } from "@tsdhn/api-client";

type Schemas = components["schemas"];
type Worker = Schemas["RemoteWorker"];
type Enrollment = Schemas["OpenEnrollment"];

const DAY_MS = 86_400_000;
const CODE_TTL_MS = 7 * DAY_MS;

/** The remote workers the preview admin page lists, kept in memory per server. */
export function createRemoteWorkersPreview(now = () => new Date()) {
  const start = now().getTime();
  const workers: Worker[] = [
    {
      worker_id: "8d0c5a52-3f1e-4b8e-9d5c-2a7f6e1b4c90",
      name: "gpu-unmsm-01",
      institution: "UNMSM",
      created_at: new Date(start - 12 * DAY_MS).toISOString(),
      last_seen_at: new Date(start - 40_000).toISOString(),
      last_host: "lab-gpu-01",
      last_image_digest: null,
    },
  ];
  const enrollments: Enrollment[] = [];

  function list(): Schemas["RemoteWorkerList"] {
    const at = now().toISOString();
    return {
      workers,
      open_enrollments: enrollments.filter((enrollment) => enrollment.expires_at > at),
    };
  }

  function enroll(institution: string): Schemas["EnrollmentIssued"] {
    const created = now();
    const expires_at = new Date(created.getTime() + CODE_TTL_MS).toISOString();
    enrollments.unshift({
      id: crypto.randomUUID(),
      institution,
      created_at: created.toISOString(),
      expires_at,
    });
    const code = `tse_preview${crypto.randomUUID().replaceAll("-", "")}`;
    return { code, institution, expires_at };
  }

  /** Revokes a worker; false when no worker has that id. */
  function revoke(workerId: string): boolean {
    const worker = workers.find((candidate) => candidate.worker_id === workerId);
    if (worker === undefined) return false;
    worker.revoked_at ??= now().toISOString();
    return true;
  }

  /** The admin's remote worker routes, or undefined for any other path. */
  function route(path: string, request: Request): Promise<Response> | undefined {
    if (request.method === "GET" && path === "/api/v1/admin/remote-workers") {
      return Promise.resolve(Response.json(list()));
    }
    if (request.method === "POST" && path === "/api/v1/admin/enrollments") {
      return request
        .json()
        .then((body: { institution: string }) =>
          Response.json(enroll(body.institution), { status: 201 }),
        );
    }
    const revoked = /^\/api\/v1\/admin\/remote-workers\/([^/]+)\/revoke$/u.exec(path);
    if (revoked !== null && request.method === "POST") {
      const found = revoke(revoked[1]);
      return Promise.resolve(
        found
          ? new Response(null, { status: 204 })
          : Response.json({ detail: "No such worker" }, { status: 404 }),
      );
    }
    return undefined;
  }

  return { route };
}
