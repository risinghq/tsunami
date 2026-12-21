import { REQUIRE_RELEASE } from "$app/env/private";
import { env } from "cloudflare:workers";
import type { z } from "zod";

import {
  claimantSchema,
  claimRequestSchema,
  completionReportSchema,
  type CompletionReport,
  enrollRequestSchema,
  failureReportSchema,
  type JobKind,
  leaseHeldSchema,
  MIN_PROTOCOL,
  progressReportSchema,
  uploadRequestSchema,
} from "#lib/schema/job.js";

import { contentEncoding, outputKey, outputSpec, requiredOutputs } from "./output-specs.js";
import * as leases from "./leases.js";
import { newestRelease, released } from "./releases.js";
import * as runs from "./runs.js";
import { afterComplete, verifies } from "./verify.js";
import { enroll, recordSeen, requireWorker, type Worker } from "./workers.js";

/**
 * The HTTP side of the worker protocol that packages/services/tsdhn_services/worker/site.py speaks.
 * Errors carry `detail`, which the worker reads from a 409.
 */

const CLAIM_HOLD_MS = 20_000;
const CLAIM_POLL_MS = 2_000;
/** Tells a worker which commit to update to. A worker that updates itself exits when it differs. */
const RELEASE_HEADER = "x-tsdhn-release";
const LEASE_GONE = "This worker no longer holds the job; stop running it";

function refuse(status: number, detail: string): Response {
  return Response.json({ detail }, { status });
}

async function parse<T extends z.ZodType>(
  request: Pick<Request, "json">,
  schema: T,
): Promise<z.infer<T> | Response> {
  const body = await request.json().catch(() => undefined);
  const parsed = schema.safeParse(body);
  return parsed.success ? parsed.data : refuse(422, parsed.error.message);
}

export async function enrollWorker(request: Request, now: Date): Promise<Response> {
  const body = await parse(request, enrollRequestSchema);
  if (body instanceof Response) return body;
  const enrolled = await enroll(body.code, body.name, now);
  if (!enrolled) return refuse(403, "The enrollment code is unknown, used or expired");
  return Response.json(enrolled, { status: 201 });
}

const wait = (ms: number) =>
  new Promise<void>((resolve) => {
    setTimeout(resolve, ms);
  });

async function claimBefore(workerId: string, deadline: number, accepts: runs.Accepts) {
  const run = await runs.claim(workerId, new Date(), accepts);
  if (run || Date.now() + CLAIM_POLL_MS >= deadline) return run;
  await wait(CLAIM_POLL_MS);
  return claimBefore(workerId, deadline, accepts);
}

/** Why the image that sent a claim may not run jobs, or null when it may. */
async function imageProblem({
  protocol,
  revision,
}: z.infer<typeof claimantSchema>): Promise<string | null> {
  const update =
    "A worker set up from the machines page updates itself; any other needs a newer image.";
  if (protocol < MIN_PROTOCOL)
    return `This worker speaks protocol ${protocol} and the site needs ${MIN_PROTOCOL}. ${update}`;
  if (REQUIRE_RELEASE !== "1") return null;
  if (revision !== null && revision !== undefined && (await released(revision))) return null;
  return (
    `This worker runs an image the release workflow did not sign (${revision ?? "no revision"}). ` +
    update
  );
}

/** Lease the next run, holding the request up to 20 s while the queue is empty. */
export async function claimJob(request: Request): Promise<Response> {
  const caller = await requireWorker(request);
  const claimant = await parse(request.clone(), claimantSchema);
  if (claimant instanceof Response) return claimant;
  await recordSeen(
    caller.id,
    { host: claimant.host ?? null, revision: claimant.revision ?? null },
    new Date(),
  );
  const problem = await imageProblem(claimant);
  if (problem !== null) return refuse(426, problem);
  const body = await parse(request, claimRequestSchema);
  if (body instanceof Response) return body;
  // Read before the claim: a lookup that fails after it would leave a job leased unanswered.
  const newest = await newestRelease();
  const headers: HeadersInit = newest === null ? {} : { [RELEASE_HEADER]: newest };
  // A worker that waits for an admin is held like one facing an empty queue, so it keeps
  // polling at the same pace and starts work on the first claim after approval.
  const claimed =
    caller.approvedAt === null
      ? await wait(CLAIM_HOLD_MS).then(() => null)
      : await claimBefore(caller.id, Date.now() + CLAIM_HOLD_MS, {
          // A lent machine's flood would need a recheck of over an hour, so only ours run them.
          kinds: verifies(caller) ? body.kinds : ["wave"],
          checks: verifies(caller),
        });
  if (!claimed) return new Response(null, { status: 204, headers });
  const { job, simulation: run } = claimed;
  const { flood, ...wave } = run.params;
  return Response.json(
    {
      job_id: job.id,
      kind: job.kind,
      lease_token: job.leaseToken,
      attempt: job.attempt,
      lease_seconds: runs.LEASE_SECONDS,
      model: run.model,
      input: job.kind === "flood" ? { ...wave, flood } : wave,
    },
    { headers },
  );
}

type Action = (id: string, caller: Worker, request: Request, origin: string) => Promise<Response>;

const ACTIONS: Record<string, Action> = {
  heartbeat: async (id, caller, request) => {
    const body = await parse(request, leaseHeldSchema);
    if (body instanceof Response) return body;
    const now = new Date();
    await recordSeen(caller.id, {}, now);
    if (!(await leases.heartbeat(id, caller.id, body.lease_token, now)))
      return refuse(409, LEASE_GONE);
    return Response.json({ cancel_requested: false, lease_seconds: runs.LEASE_SECONDS });
  },
  progress: async (id, caller, request) => {
    const body = await parse(request, progressReportSchema);
    if (body instanceof Response) return body;
    if (!(await leases.progress(id, caller.id, body, new Date()))) return refuse(409, LEASE_GONE);
    return new Response(null, { status: 204 });
  },
  uploads: async (id, caller, request, origin) => {
    const body = await parse(request, uploadRequestSchema);
    if (body instanceof Response) return body;
    const unknown = body.outputs.filter((name) => !outputSpec(name));
    if (unknown.length) return refuse(422, `Unknown outputs: ${unknown.join(", ")}`);
    const kept = body.outputs.filter((name) => outputSpec(name)?.storage !== "object");
    if (kept.length) {
      return refuse(422, `Outputs kept with the job, not uploaded: ${kept.join(", ")}`);
    }
    const held = await leases.heldJob(id, caller.id, body.lease_token);
    if (!held?.leaseExpiresAt) return refuse(409, LEASE_GONE);
    const foreign = body.outputs.filter((name) => outputSpec(name)?.job !== held.kind);
    if (foreign.length) {
      return refuse(422, `Outputs of another kind of job: ${foreign.join(", ")}`);
    }
    const lease = encodeURIComponent(body.lease_token);
    return Response.json({
      uploads: body.outputs.map((name) => {
        const contentType = outputSpec(name)?.contentType ?? "application/octet-stream";
        return {
          name,
          url: `${origin}/api/worker/jobs/${id}/outputs/${name}?lease=${lease}`,
          content_type: contentType,
          content_encoding: contentEncoding(contentType),
          expires_at: held.leaseExpiresAt?.toISOString(),
        };
      }),
    });
  },
  complete: async (id, caller, request) => {
    const body = await parse(request, completionReportSchema);
    if (body instanceof Response) return body;
    const held = await leases.heldJob(id, caller.id, body.lease_token);
    if (!held) return refuse(409, LEASE_GONE);
    const problem =
      completionProblem(body, held.kind) ?? (await missingObjects(held.simulationId, body.outputs));
    if (problem !== null) return refuse(422, problem);
    const now = new Date();
    const claimed = await leases.complete(id, caller.id, body, now);
    if (claimed === null) return refuse(409, LEASE_GONE);
    await afterComplete(claimed, caller, now);
    return new Response(null, { status: 204 });
  },
  release: async (id, caller, request) => {
    const body = await parse(request, leaseHeldSchema);
    if (body instanceof Response) return body;
    if (!(await leases.release(id, caller.id, body.lease_token, new Date())))
      return refuse(409, LEASE_GONE);
    return new Response(null, { status: 204 });
  },
  fail: async (id, caller, request) => {
    const body = await parse(request, failureReportSchema);
    if (body instanceof Response) return body;
    const result = await leases.fail(id, caller.id, body, new Date());
    return result ? Response.json(result) : refuse(409, LEASE_GONE);
  },
};

export async function jobAction(
  id: string,
  action: string,
  request: Request,
  origin: string,
): Promise<Response> {
  // hasOwn, so a path like /toString does not reach Object.prototype.
  if (!Object.hasOwn(ACTIONS, action)) return refuse(404, "Not found");
  const caller = await requireWorker(request);
  return ACTIONS[action](id, caller, request, origin);
}

function completionProblem(report: CompletionReport, kind: JobKind): string | null {
  const unknown = report.outputs.filter((name) => !outputSpec(name));
  if (unknown.length) return `Unknown outputs: ${unknown.join(", ")}`;
  const foreign = report.outputs.filter((name) => outputSpec(name)?.job !== kind);
  if (foreign.length) return `Outputs of another kind of job: ${foreign.join(", ")}`;
  const missing = requiredOutputs(kind).filter((name) => !report.outputs.includes(name));
  if (missing.length) return `Required outputs missing: ${missing.join(", ")}`;
  if (kind === "wave" && (!report.calculation || !report.travel_times)) {
    return "A wave job reports its calculation and travel times";
  }
  const named = report.outputs.filter((name) => outputSpec(name)?.storage === "document").sort();
  const given = Object.keys(report.documents).sort();
  if (named.join() !== given.join()) {
    return `documents must hold exactly the named document outputs: ${named.join(", ")}`;
  }
  return null;
}

async function missingObjects(simulationId: string, outputs: string[]): Promise<string | null> {
  const objects = outputs.flatMap((name) => {
    const spec = outputSpec(name);
    return spec?.storage === "object" ? [spec] : [];
  });
  const heads = await Promise.all(
    objects.map((spec) => env.FILES.head(outputKey(simulationId, spec))),
  );
  const absent = objects.filter((_, index) => heads[index] === null).map((spec) => spec.name);
  return absent.length ? `Outputs not uploaded: ${absent.join(", ")}` : null;
}

/** Store one output the worker PUTs to the URL `uploads` gave it. The lease token authorizes it. */
export async function putOutput(
  id: string,
  name: string,
  request: Request,
  lease: string | null,
): Promise<Response> {
  const spec = outputSpec(name);
  if (spec?.storage !== "object") return refuse(404, "Not found");
  const leased = lease === null ? undefined : await leases.leasedJob(id, lease);
  if (leased?.kind !== spec.job) return refuse(409, LEASE_GONE);
  if (!request.body) return refuse(422, "The output body is empty");
  // R2 stores a stream only when its length is known, which Content-Length gives it.
  if (request.headers.get("content-length") === null)
    return refuse(411, "Content-Length is required");
  await env.FILES.put(outputKey(leased.simulationId, spec), request.body, {
    httpMetadata: {
      contentType: spec.contentType,
      contentEncoding: request.headers.get("content-encoding") ?? undefined,
    },
  });
  return new Response(null, { status: 204 });
}
