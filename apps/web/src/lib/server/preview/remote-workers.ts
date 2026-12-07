import type { components } from "@tsdhn/api-client";
import { z } from "zod";

type Schemas = components["schemas"];

interface State {
  workers: Schemas["RemoteWorker"][];
  enrollments: Schemas["OpenEnrollment"][];
  now: () => Date;
}

const DAY_MS = 86_400_000;
const CODE_TTL_MS = 7 * DAY_MS;
const REVOKE = /^\/api\/v1\/admin\/remote-workers\/([^/]+)\/revoke$/u;

function list({ workers, enrollments, now }: State): Schemas["RemoteWorkerList"] {
  const at = now().toISOString();
  return { workers, open_enrollments: enrollments.filter((code) => code.expires_at > at) };
}

function enroll({ enrollments, now }: State, institution: string): Schemas["EnrollmentIssued"] {
  const created = now();
  const expires_at = new Date(created.getTime() + CODE_TTL_MS).toISOString();
  const id = crypto.randomUUID();
  enrollments.unshift({ id, institution, created_at: created.toISOString(), expires_at });
  return { code: `tse_preview${id.replaceAll("-", "")}`, institution, expires_at };
}

/** Revoking twice keeps the first time, as the API does. */
function revoke({ workers, now }: State, workerId: string): Response {
  const worker = workers.find((candidate) => candidate.worker_id === workerId);
  if (worker === undefined) return Response.json({ detail: "No such worker" }, { status: 404 });
  worker.revoked_at ??= now().toISOString();
  return new Response(null, { status: 204 });
}

/** The admin's remote worker routes, kept in memory for the life of the preview server. */
export function createRemoteWorkersPreview(now = () => new Date()) {
  const state: State = {
    workers: [
      {
        worker_id: "8d0c5a52-3f1e-4b8e-9d5c-2a7f6e1b4c90",
        name: "gpu-unmsm-01",
        institution: "UNMSM",
        created_at: new Date(now().getTime() - 12 * DAY_MS).toISOString(),
        last_seen_at: new Date(now().getTime() - 40_000).toISOString(),
        last_host: "lab-gpu-01",
        last_image_digest: null,
      },
    ],
    enrollments: [],
    now,
  };

  /** The response for an admin remote worker route, or undefined for any other path. */
  function route(path: string, request: Request): Promise<Response> | undefined {
    if (request.method === "GET" && path === "/api/v1/admin/remote-workers") {
      return Promise.resolve(Response.json(list(state)));
    }
    if (request.method === "POST" && path === "/api/v1/admin/enrollments") {
      return request
        .json()
        .then((body) => z.object({ institution: z.string() }).parse(body))
        .then(({ institution }) => Response.json(enroll(state, institution), { status: 201 }));
    }
    const revoked = REVOKE.exec(path);
    if (revoked !== null && request.method === "POST") {
      return Promise.resolve(revoke(state, revoked[1]));
    }
    return undefined;
  }

  return { route };
}
