import { eq } from "drizzle-orm";
import { afterAll, describe, expect, it, vi } from "vitest";

import { openTestDatabase } from "../../../../test/d1.ts";
import { simulation, worker } from "#lib/server/db/schema.js";

import { claim, enqueue } from "./runs.js";
import { jobAction } from "./worker-api.js";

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

const post = (token: string, body: unknown) =>
  new Request("https://tsunami.test/api/worker/jobs/run/release", {
    method: "POST",
    headers: { authorization: `Bearer ${token}`, "content-type": "application/json" },
    body: JSON.stringify(body),
  });

describe("the release action", () => {
  it("gives the run back to the queue once, and only for the lease holder", async () => {
    const holder = await addWorker("w1");
    const other = await addWorker("w2");
    await enqueue({ id: "run", userId: null, params: INPUT, model: "forecast" }, T0);
    const run = await claim("w1", T0, { points: true, checks: true, floods: "also" });
    const body = { lease_token: run?.leaseToken };

    const stranger = await jobAction("run", "release", post(other, body), "https://tsunami.test");
    expect(stranger.status).toBe(409);

    const released = await jobAction("run", "release", post(holder, body), "https://tsunami.test");
    expect(released.status).toBe(204);
    const [row] = await db.select().from(simulation).where(eq(simulation.id, "run"));
    expect(row).toMatchObject({ status: "queued", attempt: 0, leaseToken: null });

    const again = await jobAction("run", "release", post(holder, body), "https://tsunami.test");
    expect(again.status).toBe(409);
    expect(await again.json()).toEqual({
      detail: "This worker no longer holds the job; stop running it",
    });
  });
});
