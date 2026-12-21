import { gzipSync } from "node:zlib";

import { eq } from "drizzle-orm";
import { afterAll, describe, expect, it, vi } from "vitest";

import { openTestDatabase } from "../../../../test/d1.ts";
import { statusOf } from "../../../../test/http-error.ts";
import { enrollment, job as jobTable, simulation } from "#lib/server/db/schema.js";
import { enqueue } from "#lib/server/jobs/runs.js";

import { POST as enrollRoute } from "../../api/worker/enroll/+server";
import { POST as actionRoute } from "../../api/worker/jobs/[id]/[action]/+server";
import { PUT as outputRoute } from "../../api/worker/jobs/[id]/outputs/[name]/+server";
import { POST as claimRoute } from "../../api/worker/jobs/claim/+server";
import { actions, load } from "./+page.server";
import { load as loadRun } from "./runs/[id]/+page.server";

const mocks = vi.hoisted(() => ({ env: {} as Record<string, unknown> }));
vi.mock("cloudflare:workers", () => ({ env: mocks.env }));
vi.mock("$app/env/private", () => ({ ADMIN_EMAILS: "ops@example.com", REQUIRE_RELEASE: "" }));

const { db, env, addUser, close } = await openTestDatabase();
Object.assign(mocks.env, env);
afterAll(close);
await addUser("user-1");

const ORIGIN = "https://web.example";
const admin = { id: "user-1", email: "ops@example.com", emailVerified: true };
const strangers = [
  ["another account", { ...admin, email: "ana@example.com" }],
  ["an unverified admin address", { ...admin, emailVerified: false }],
] as const;

function form(user: object, fields: Record<string, string>) {
  const body = new FormData();
  for (const [name, value] of Object.entries(fields)) body.set(name, value);
  const request = new Request(`${ORIGIN}/admin`, { method: "POST", body });
  return { locals: { user }, request } as never;
}

function workerPost(path: string, token: string | null, body: unknown) {
  return new Request(`${ORIGIN}/api/worker/${path}`, {
    method: "POST",
    headers: token === null ? {} : { authorization: `Bearer ${token}` },
    body: JSON.stringify(body),
  });
}

const claim = (token: string | null) =>
  claimRoute({
    request: workerPost("jobs/claim", token, { host: "node-1", protocol: 3, kinds: ["wave"] }),
  } as never);

const act = (id: string, action: string, token: string, body: object) =>
  actionRoute({
    params: { id, action },
    request: workerPost(`jobs/${id}/${action}`, token, body),
    url: new URL(`${ORIGIN}/api/worker/jobs/${id}/${action}`),
  } as never);

const adminPage = () => load({ locals: { user: admin }, url: new URL(`${ORIGIN}/admin`) } as never);

const runPage = (id: string, user: object = admin) =>
  loadRun({ locals: { user }, params: { id } } as never);

const runRow = async (id: string) =>
  (await db.select().from(simulation).where(eq(simulation.id, id)))[0];

const jobRow = async (id: string) =>
  (await db.select().from(jobTable).where(eq(jobTable.id, id)))[0];

const CALCULATION = {
  length: 400,
  width: 100,
  dislocation: 8,
  seismic_moment: 4e21,
  tsunami_warning: "Genera un tsunami",
  distance_to_coast: 120,
  azimuth: 1,
  dip: 18,
  epicenter_location: "mar",
  rectangle_parameters: { L: 400 },
  rectangle_corners: [{ lat: -12, lon: -77 }],
};
const TRAVEL_TIMES = {
  arrival_times: { Callao: "2026-10-09T09:50:00Z" },
  distances: { Callao: 80 },
};

describe("admin page", () => {
  it.each(strangers)("answers not found to %s", async (_, user) => {
    expect(await statusOf(load({ locals: { user } } as never))).toBe(404);
    expect(await statusOf(runPage("any", user))).toBe(404);
    expect(await statusOf(actions.enroll(form(user, { institution: "IGP" })))).toBe(404);
    expect(await statusOf(actions.revoke(form(user, { worker_id: "any" })))).toBe(404);
    expect(await statusOf(actions.approve(form(user, { worker_id: "any" })))).toBe(404);
    expect(await statusOf(actions.retireOlder(form(user, {})))).toBe(404);
  });

  it("answers not found for an unknown run", async () => {
    expect(await statusOf(runPage("missing"))).toBe(404);
  });

  it.each([
    ["a blank name", "   "],
    ["a name over 80 characters", "x".repeat(81)],
  ])("refuses an institution with %s and issues no code", async (_, institution) => {
    expect(await actions.enroll(form(admin, { institution }))).toMatchObject({ status: 400 });
    expect(await db.select().from(enrollment)).toEqual([]);
  });

  it.each([
    ["revoking", actions.revoke],
    ["approving", actions.approve],
  ])("answers not found when %s an unknown worker", async (_, action) => {
    expect(await action(form(admin, { worker_id: "missing" }))).toMatchObject({ status: 404 });
  });
});

describe("a remote worker, from enrollment to revocation", () => {
  it("enrolls, runs one simulation and loses access when revoked", async () => {
    const issued = await actions.enroll(form(admin, { institution: "  IGP " }));
    const { code } = (issued as { enrollment: { code: string; institution: string } }).enrollment;
    expect(issued).toMatchObject({ enrollment: { institution: "IGP" } });
    expect(code).toMatch(/^tse_/u);

    const enrollWith = (body: object) =>
      enrollRoute({ request: workerPost("enroll", null, body) } as never);
    expect((await enrollWith({ code })).status).toBe(422);
    const enrolled = await enrollWith({ code, name: "node-1" });
    expect(enrolled.status).toBe(201);
    const { token, worker_id: workerId } = (await enrolled.json()) as Record<string, string>;
    expect((await enrollWith({ code, name: "node-2" })).status).toBe(403);

    expect(await statusOf(claim(null))).toBe(401);
    expect(await statusOf(claim("tsw_forged"))).toBe(401);

    const input = { Mw: 8.4, h: 25, lat0: -12.1, lon0: -77.2, origin: "2026-10-09T09:30:00Z" };
    await enqueue({ id: "run-1", userId: "user-1", params: input, model: "forecast" }, new Date());
    const claimed = await claim(token);
    const job = (await claimed.json()) as { job_id: string; lease_token: string };
    expect(job).toMatchObject({
      kind: "wave",
      attempt: 1,
      model: "forecast",
      input,
    });
    const jobId = job.job_id;
    const lease = { lease_token: job.lease_token };
    const stolen = { lease_token: crypto.randomUUID() };

    expect((await act(jobId, "heartbeat", token, stolen)).status).toBe(409);
    expect((await act(jobId, "heartbeat", token, lease)).status).toBe(204);

    const progress = {
      ...lease,
      message: "Propagando",
      step: "propagation",
      step_index: 3,
      total_steps: 8,
    };
    expect((await act(jobId, "progress", token, progress)).status).toBe(204);
    expect(await jobRow(jobId)).toMatchObject({ details: "Propagando", stepIndex: 3 });
    const busy = (await adminPage()) as {
      overview: { workers: { jobs: unknown[] }[] };
    };
    expect(busy.overview.workers[0]?.jobs).toEqual([
      expect.objectContaining({ simulation_id: "run-1", model: "forecast", step: "propagation" }),
    ]);

    expect((await act(jobId, "uploads", token, { ...lease, outputs: ["input"] })).status).toBe(422);
    const uploads = await act(jobId, "uploads", token, {
      ...lease,
      outputs: ["travel_times_csv"],
    });
    const [upload] = ((await uploads.json()) as { uploads: { url: string }[] }).uploads;
    expect(upload).toMatchObject({ content_type: "text/csv", content_encoding: "gzip" });

    const documents = { input, runtime: { seconds: 40 } };
    const report = {
      ...lease,
      calculation: CALCULATION,
      travel_times: TRAVEL_TIMES,
      outputs: ["input", "runtime", "calculation", "travel_times_json", "travel_times_csv"],
      documents,
    };
    const complete = (body: object) => act(jobId, "complete", token, body);
    expect((await complete({ ...report, outputs: report.outputs.slice(1) })).status).toBe(422);
    expect((await complete({ ...report, documents: { input } })).status).toBe(422);
    const early = await complete(report);
    expect(early.status).toBe(422);
    expect(await early.json()).toHaveProperty(
      "detail",
      expect.stringContaining("travel_times_csv"),
    );

    const csv = "puerto,llegada\nCallao,00:20\n";
    const url = new URL(upload.url);
    const body = gzipSync(csv);
    const put = (leaseToken: string, headers: Record<string, string>) =>
      outputRoute({
        params: { id: jobId, name: "travel_times_csv" },
        url: new URL(`${url.pathname}?lease=${leaseToken}`, ORIGIN),
        request: new Request(url, { method: "PUT", headers, body }),
      } as never);
    const sized = { "content-encoding": "gzip", "content-length": String(body.length) };
    expect((await put(stolen.lease_token, sized)).status).toBe(409);
    expect((await put(job.lease_token, { "content-encoding": "gzip" })).status).toBe(411);
    expect((await put(job.lease_token, sized)).status).toBe(204);
    const stored = await env.FILES.get("simulations/run-1/outputs/travel_times.csv");
    expect(stored?.httpMetadata).toMatchObject({
      contentType: "text/csv",
      contentEncoding: "gzip",
    });

    expect((await complete(report)).status).toBe(204);
    expect(await runRow("run-1")).toMatchObject({
      status: "completed",
      documents,
      calculation: CALCULATION,
    });
    expect(await jobRow(jobId)).toMatchObject({ status: "completed", leaseToken: null });
    expect((await act(jobId, "heartbeat", token, lease)).status).toBe(409);

    expect(await runPage("run-1")).toMatchObject({
      report: {
        run: { id: "run-1", status: "completed" },
        jobs: [
          {
            kind: "wave",
            events: [
              { kind: "claimed", attempt: 1, worker_name: "node-1" },
              { kind: "step", step: "propagation" },
              { kind: "completed" },
            ],
          },
        ],
      },
    });

    const page = (await adminPage()) as {
      overview: { workers: unknown[]; recent_jobs: unknown[] };
    };
    expect(page.overview.workers).toEqual([
      expect.objectContaining({
        worker_id: workerId,
        name: "node-1",
        institution: "IGP",
        online: true,
        jobs: [],
      }),
    ]);
    expect(page.overview.recent_jobs).toEqual([
      expect.objectContaining({
        simulation_id: "run-1",
        status: "completed",
        worker_names: ["node-1"],
      }),
    ]);

    expect(await actions.revoke(form(admin, { worker_id: workerId }))).toEqual({
      revoked: workerId,
    });
    expect(await statusOf(claim(token))).toBe(401);

    // A second machine joins and a run waits unassigned: the active machine lists first,
    // the revoked one last, and the waiting run names no machine.
    const next = await actions.enroll(form(admin, { institution: "UNI" }));
    const nextCode = (next as { enrollment: { code: string } }).enrollment.code;
    const second = await enrollWith({ code: nextCode, name: "node-2" });
    const secondToken = ((await second.json()) as Record<string, string>).token;
    expect((await claim(secondToken)).status).toBe(204);
    await enqueue({ id: "run-2", userId: "user-1", params: input, model: "forecast" }, new Date());

    const after = (await adminPage()) as {
      overview: {
        workers: { name: string; online: boolean; revoked_at: string | null }[];
        recent_jobs: { simulation_id: string; worker_names: string[] }[];
      };
    };
    expect(after.overview.workers.map(({ name, online }) => [name, online])).toEqual([
      ["node-2", true],
      ["node-1", false],
    ]);
    expect(after.overview.workers[1]?.revoked_at).not.toBeNull();
    expect(after.overview.recent_jobs[0]).toMatchObject({
      simulation_id: "run-2",
      worker_names: [],
    });
  });
});
