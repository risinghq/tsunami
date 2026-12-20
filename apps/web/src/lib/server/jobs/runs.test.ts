import { eq } from "drizzle-orm";
import { afterAll, beforeEach, describe, expect, it, vi } from "vitest";

import { openTestDatabase } from "../../../../test/d1.ts";
import { simulation } from "#lib/server/db/schema.js";

import { claim, enqueue, fail, heartbeat, LEASE_SECONDS, progress, release } from "./runs.js";

const mocks = vi.hoisted(() => ({ env: {} as Record<string, unknown> }));
vi.mock("cloudflare:workers", () => ({ env: mocks.env }));

const { db, env, close } = await openTestDatabase();
Object.assign(mocks.env, env);
afterAll(close);

const T0 = new Date("2026-12-01T12:00:00Z");
const at = (seconds: number) => new Date(T0.getTime() + seconds * 1000);
const lapse = LEASE_SECONDS + 1;
const INPUT = { Mw: 8.4, h: 25, lat0: -12.1, lon0: -77.2, origin: "2026-12-01T11:50:00Z" };

const row = async () => (await db.select().from(simulation).where(eq(simulation.id, "run")))[0];

/** A worker of ours that speaks the current protocol. */
const ANY = { points: true, checks: true, floods: "also" } as const;

async function claimed(workerId: string, seconds: number) {
  const run = await claim(workerId, at(seconds), ANY);
  if (run === null || run.leaseToken === null)
    throw new Error(`${workerId} claimed nothing at +${seconds}s`);
  return run.leaseToken;
}

const failure = (token: string, transient: boolean) => ({
  lease_token: token,
  error_type: "MemoryError",
  message: "/srv/jobs/run: out of memory",
  transient,
});

describe("a run's attempts", () => {
  beforeEach(async () => {
    await db.delete(simulation);
    await enqueue({ id: "run", userId: null, params: INPUT, model: "forecast" }, T0);
  });

  it("queues a transient failure again after 15, then 30 seconds, and fails the third", async () => {
    const first = await claimed("w1", 0);
    expect(await fail("run", "w1", failure(first, true), at(0))).toEqual({ will_retry: true });
    expect(await claim("w1", at(14), ANY)).toBeNull();

    const second = await claimed("w1", 15);
    expect(await fail("run", "w1", failure(second, true), at(15))).toEqual({ will_retry: true });
    expect(await claim("w1", at(44), ANY)).toBeNull();

    const third = await claimed("w1", 45);
    expect(await fail("run", "w1", failure(third, true), at(45))).toEqual({ will_retry: false });
    expect(await row()).toMatchObject({
      status: "failed",
      attempt: 3,
      error: "Simulation failed (MemoryError)",
    });
  });

  it("fails a permanent error at once and names its step, not its message", async () => {
    const token = await claimed("w1", 0);
    await db.update(simulation).set({ step: "propagation" });

    expect(await fail("run", "w1", failure(token, false), at(1))).toEqual({ will_retry: false });
    expect(await row()).toMatchObject({
      status: "failed",
      error: "Simulation failed at step 'propagation' (MemoryError)",
      finishedAt: at(1),
    });
  });

  it("gives a lapsed lease to the next worker, and the first one's writes change nothing", async () => {
    const first = await claimed("w1", 0);
    expect(await claim("w2", at(LEASE_SECONDS - 1), ANY)).toBeNull();

    await claimed("w2", lapse);
    expect(await heartbeat("run", "w1", first, at(lapse))).toBe(false);
    expect(await fail("run", "w1", failure(first, false), at(lapse))).toBeNull();
    expect(await row()).toMatchObject({
      status: "running",
      workerId: "w2",
      attempt: 2,
      startedAt: T0,
    });
  });

  it("does not count an attempt its worker released, and only the holder may release", async () => {
    const first = await claimed("w1", 0);
    expect(await release("run", "w2", first, at(5))).toBe(false);
    expect(await release("run", "w1", first, at(5))).toBe(true);
    expect(await row()).toMatchObject({ status: "queued", attempt: 0, leaseToken: null });

    await claimed("w2", 5);
    expect(await release("run", "w1", first, at(6))).toBe(false);
    expect(await row()).toMatchObject({ status: "running", workerId: "w2", attempt: 1 });
  });

  it("fails a run whose last attempt's lease lapsed", async () => {
    await claimed("w1", 0);
    await claimed("w1", lapse);
    await claimed("w1", 2 * lapse);

    expect(await claim("w2", at(3 * lapse), ANY)).toBeNull();
    expect(await row()).toMatchObject({
      status: "failed",
      error: "Simulation stopped without reporting a result",
      leaseToken: null,
    });
  });
});

describe("a run that floods a coast", () => {
  const flood = { coast: "callao", terrain: "deltadtm" };

  beforeEach(async () => {
    await db.delete(simulation);
    await enqueue({ id: "run", userId: null, params: { ...INPUT, flood }, model: "forecast" }, T0);
  });

  it("waits for a process that takes floods", async () => {
    expect(await claim("forecasts", at(0), { ...ANY, floods: "none" })).toBeNull();
    expect(await claim("floods", at(0), { ...ANY, floods: "only" })).toMatchObject({ id: "run" });
  });

  it("is all that a process of floods only takes", async () => {
    await db.update(simulation).set({ params: INPUT });
    expect(await claim("floods", at(0), { ...ANY, floods: "only" })).toBeNull();
    expect(await claim("forecasts", at(0), { ...ANY, floods: "none" })).toMatchObject({
      id: "run",
    });
  });

  it("keeps a step's share through a bare message, and drops it at the next step", async () => {
    const token = await claimed("w1", 0);
    const report = { lease_token: token, message: "Corriendo" };
    await progress("run", "w1", { ...report, step: "inundation", fraction: 0.42 });
    await progress("run", "w1", report);
    expect(await row()).toMatchObject({ step: "inundation", stepFraction: 0.42 });

    await progress("run", "w1", { ...report, step: "outputs" });
    expect(await row()).toMatchObject({ step: "outputs", stepFraction: null });
  });
});

describe("a run with custom points", () => {
  beforeEach(async () => {
    await db.delete(simulation);
    const params = { ...INPUT, points: [{ name: "Playa Norte", lat: -12.3, lon: -77.0 }] };
    await enqueue({ id: "run", userId: null, params, model: "forecast" }, T0);
  });

  it("waits for a worker that reports points", async () => {
    expect(await claim("old", at(0), { ...ANY, points: false })).toBeNull();
    expect(await claim("new", at(0), ANY)).toMatchObject({ workerId: "new" });
  });
});
