import { eq } from "drizzle-orm";
import { afterAll, describe, expect, it, vi } from "vitest";

import protocol from "../../../../../../packages/services/tests/data/worker-protocol.json" with { type: "json" };
import { openTestDatabase } from "../../../../test/d1.ts";
import {
  claimRequestSchema,
  completionReportSchema,
  failureReportSchema,
  leaseHeldSchema,
  progressReportSchema,
  uploadRequestSchema,
} from "#lib/schema/job.js";
import { job, release, worker } from "#lib/server/db/schema.js";

import { claim, enqueue } from "./runs.js";
import { claimJob, jobAction } from "./worker-api.js";

const mocks = vi.hoisted(() => ({ env: {} as Record<string, unknown> }));
vi.mock("cloudflare:workers", () => ({ env: mocks.env }));
vi.mock("$app/env/private", () => ({ REQUIRE_RELEASE: "" }));

const { db, env, close } = await openTestDatabase();
Object.assign(mocks.env, env);
afterAll(close);

const T0 = new Date("2026-12-01T12:00:00Z");
const INPUT = { Mw: 8.4, h: 25, lat0: -12.1, lon0: -77.2, origin: "2026-12-01T11:50:00Z" };

async function sha256(text: string): Promise<string> {
  const bytes = new Uint8Array(
    await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text)),
  );
  return Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join("");
}

async function addWorker(id: string): Promise<string> {
  const token = `token-${id}`;
  await db.insert(worker).values({
    id,
    name: id,
    institution: "DHN",
    tokenHash: await sha256(token),
    createdAt: T0,
    approvedAt: T0,
  });
  return token;
}

const post = (path: string, token: string, body: unknown) =>
  new Request(`https://tsunami.test/api/worker/jobs/${path}`, {
    method: "POST",
    headers: { authorization: `Bearer ${token}`, "content-type": "application/json" },
    body: JSON.stringify(body),
  });

describe("the release action", () => {
  it("gives the job back to the queue once, and only for the lease holder", async () => {
    const holder = await addWorker("w1");
    const other = await addWorker("w2");
    await enqueue({ id: "run", userId: null, params: INPUT, model: "forecast" }, T0);
    const claimed = await claim("w1", T0, { kinds: ["wave"], checks: true });
    if (!claimed) throw new Error("w1 claimed nothing");
    const id = claimed.job.id;
    const body = { lease_token: claimed.job.leaseToken };
    const act = (token: string) =>
      jobAction(id, "release", post(`${id}/release`, token, body), "https://tsunami.test");

    expect((await act(other)).status).toBe(409);

    expect((await act(holder)).status).toBe(204);
    const [row] = await db.select().from(job).where(eq(job.id, id));
    expect(row).toMatchObject({ status: "queued", attempt: 0, leaseToken: null });

    const again = await act(holder);
    expect(again.status).toBe(409);
    expect(await again.json()).toEqual({
      detail: "This worker no longer holds the job; stop running it",
    });
  });
});

describe("the worker protocol", () => {
  it("accepts each request the worker sends", () => {
    const schemas = {
      claim: claimRequestSchema,
      heartbeat: leaseHeldSchema,
      progress: progressReportSchema,
      uploads: uploadRequestSchema,
      complete: completionReportSchema,
      fail: failureReportSchema,
      release: leaseHeldSchema,
    };
    for (const [action, body] of Object.entries(protocol.requests)) {
      const parsed = schemas[action as keyof typeof schemas].safeParse(body);
      expect(parsed.error, action).toBeUndefined();
    }
  });

  it("answers a claim with the job the worker reads", async () => {
    const token = await addWorker("w3");
    const recorded = protocol.claim_response;
    await enqueue({ id: "claimed", userId: null, params: recorded.input, model: "forecast" }, T0);

    const response = await claimJob(post("claim", token, protocol.requests.claim));

    expect(await response.json()).toEqual({
      ...recorded,
      job_id: expect.any(String) as unknown,
      lease_token: expect.any(String) as unknown,
    });
  });

  it("tells an image below the oldest protocol to update", async () => {
    const token = await addWorker("w4");

    const response = await claimJob(post("claim", token, { host: "old" }));

    expect(response.status).toBe(426);
    expect(await response.json()).toEqual({
      detail:
        "This worker speaks protocol 1 and the site needs 3. " +
        "A worker set up from the machines page updates itself; any other needs a newer image.",
    });
  });

  it("names the newest release with a job and without one", async () => {
    const token = await addWorker("w5");
    const newest = "a".repeat(40);
    await db.insert(release).values({ revision: newest, digest: "sha256:0", createdAt: T0 });
    await enqueue({ id: "last", userId: null, params: INPUT, model: "forecast" }, T0);
    const ask = () => claimJob(post("claim", token, protocol.requests.claim));

    const withJob = await ask();
    expect([withJob.status, withJob.headers.get("x-tsdhn-release")]).toEqual([200, newest]);

    await db.delete(job);
    // An empty queue holds the claim; the fake clock runs through the hold.
    vi.useFakeTimers({ shouldAdvanceTime: true, advanceTimeDelta: 1000 });
    const idle = await ask().finally(() => {
      vi.useRealTimers();
    });
    expect([idle.status, idle.headers.get("x-tsdhn-release")]).toEqual([204, newest]);
  });
});
