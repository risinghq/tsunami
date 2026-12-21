import { and, eq } from "drizzle-orm";
import { afterAll, beforeEach, describe, expect, it, vi } from "vitest";

import { openTestDatabase } from "../../../../test/d1.ts";
import type { JobKind } from "#lib/schema/job.js";
import { job, simulation, user } from "#lib/server/db/schema.js";

import { eventsOf } from "./events.js";
import { type Accepts, claim, enqueue, LEASE_SECONDS } from "./runs.js";
import { complete, fail, heartbeat, progress, release } from "./leases.js";
import { FAILED_DETAILS } from "./settle.js";

const mocks = vi.hoisted(() => ({ env: {} as Record<string, unknown> }));
vi.mock("cloudflare:workers", () => ({ env: mocks.env }));

const { db, env, close } = await openTestDatabase();
Object.assign(mocks.env, env);
afterAll(close);

const T0 = new Date("2026-12-01T12:00:00Z");
const at = (seconds: number) => new Date(T0.getTime() + seconds * 1000);
const lapse = LEASE_SECONDS + 1;
const INPUT = { Mw: 8.4, h: 25, lat0: -12.1, lon0: -77.2, origin: "2026-12-01T11:50:00Z" };
const FLOOD = { coast: "callao", terrain: "deltadtm" };

const run = async () => (await db.select().from(simulation).where(eq(simulation.id, "run")))[0];
const jobOf = async (kind: JobKind) =>
  (
    await db
      .select()
      .from(job)
      .where(and(eq(job.simulationId, "run"), eq(job.kind, kind)))
  )[0];

/** A worker of ours that runs every kind of job. */
const ANY: Accepts = { kinds: ["wave", "flood"], checks: true };

async function claimed(workerId: string, seconds: number, accepts: Accepts = ANY) {
  const lease = await claim(workerId, at(seconds), accepts);
  if (lease === null || lease.job.leaseToken === null)
    throw new Error(`${workerId} claimed nothing at +${seconds}s`);
  return { id: lease.job.id, token: lease.job.leaseToken };
}

const failure = (token: string, transient: boolean) => ({
  lease_token: token,
  error_type: "MemoryError",
  message: "/srv/jobs/run: out of memory",
  transient,
});

const completion = (token: string, kind: JobKind) => ({
  lease_token: token,
  outputs: [kind === "wave" ? "calculation" : "flood_summary"],
  documents: {},
  calculation: null,
  travel_times: null,
});

async function enqueueRun(params: Record<string, unknown> = {}) {
  await db.delete(simulation);
  await enqueue(
    { id: "run", userId: null, params: { ...INPUT, ...params }, model: "forecast", checkOf: null },
    T0,
  );
}

describe("a job's attempts", () => {
  beforeEach(() => enqueueRun());

  it("queues a transient failure again after 15, then 30 seconds, and fails the third", async () => {
    const first = await claimed("w1", 0);
    expect(await fail(first.id, "w1", failure(first.token, true), at(0))).toEqual({
      will_retry: true,
    });
    expect(await claim("w1", at(14), ANY)).toBeNull();

    const second = await claimed("w1", 15);
    expect(await fail(second.id, "w1", failure(second.token, true), at(15))).toEqual({
      will_retry: true,
    });
    expect(await claim("w1", at(44), ANY)).toBeNull();

    const third = await claimed("w1", 45);
    expect(await fail(third.id, "w1", failure(third.token, true), at(45))).toEqual({
      will_retry: false,
    });
    expect(await jobOf("wave")).toMatchObject({ status: "failed", attempt: 3 });
    expect(await run()).toMatchObject({
      status: "failed",
      details: FAILED_DETAILS.infrastructure,
      error: "Simulation failed (MemoryError)",
    });
  });

  it("fails a permanent error at once and names its step, not its message", async () => {
    const lease = await claimed("w1", 0);
    await db.update(job).set({ step: "propagation" });

    expect(await fail(lease.id, "w1", failure(lease.token, false), at(1))).toEqual({
      will_retry: false,
    });
    expect(await run()).toMatchObject({
      status: "failed",
      details: FAILED_DETAILS.program,
      error: "Simulation failed at step 'propagation' (MemoryError)",
      finishedAt: at(1),
    });
  });

  it("gives a lapsed lease to the next worker, and the first one's writes change nothing", async () => {
    const first = await claimed("w1", 0);
    expect(await claim("w2", at(LEASE_SECONDS - 1), ANY)).toBeNull();

    await claimed("w2", lapse);
    expect(await heartbeat(first.id, "w1", first.token, at(lapse))).toBe(false);
    expect(await fail(first.id, "w1", failure(first.token, false), at(lapse))).toBeNull();
    expect(await jobOf("wave")).toMatchObject({
      status: "running",
      workerId: "w2",
      attempt: 2,
      startedAt: T0,
    });
    expect(await run()).toMatchObject({ status: "running", startedAt: T0 });
  });

  it("does not count an attempt its worker released, and only the holder may release", async () => {
    const first = await claimed("w1", 0);
    expect(await release(first.id, "w2", first.token, at(5))).toBe(false);
    expect(await release(first.id, "w1", first.token, at(5))).toBe(true);
    expect(await jobOf("wave")).toMatchObject({ status: "queued", attempt: 0, leaseToken: null });

    await claimed("w2", 5);
    expect(await release(first.id, "w1", first.token, at(6))).toBe(false);
    expect(await jobOf("wave")).toMatchObject({ status: "running", workerId: "w2", attempt: 1 });
  });

  it("fails a run whose last attempt's lease lapsed", async () => {
    await claimed("w1", 0);
    await claimed("w1", lapse);
    await claimed("w1", 2 * lapse);

    expect(await claim("w2", at(3 * lapse), ANY)).toBeNull();
    expect(await jobOf("wave")).toMatchObject({ status: "failed", leaseToken: null });
    expect(await run()).toMatchObject({
      status: "failed",
      details: FAILED_DETAILS.lost,
      error: "Simulation stopped without reporting a result",
    });
  });
});

describe("a run's history", () => {
  const history = async () =>
    (await eventsOf("run")).map((event) => [event.kind, event.attempt, event.step]);

  it("keeps each attempt's step and error after the next one starts", async () => {
    await enqueueRun();
    const first = await claimed("w1", 0);
    const report = { lease_token: first.token, message: "Corriendo", step: "propagation" };
    await progress(first.id, "w1", { ...report, fraction: 0.1 }, at(1));
    await progress(first.id, "w1", { ...report, fraction: 0.2 }, at(2));
    const traceback = "Traceback (most recent call last)\nMemoryError\n";
    await fail(first.id, "w1", { ...failure(first.token, true), traceback }, at(3));
    const second = await claimed("w1", 20);
    await fail(second.id, "w1", failure(second.token, false), at(21));

    expect(await history()).toEqual([
      ["claimed", 1, null],
      ["step", 1, "propagation"],
      ["retried", 1, "propagation"],
      ["claimed", 2, null],
      ["failed", 2, null],
    ]);
    expect((await eventsOf("run"))[2]).toMatchObject({
      job_kind: "wave",
      error_type: "MemoryError",
      message: "/srv/jobs/run: out of memory",
      traceback,
      created_at: at(3),
    });
  });

  it("records a released and a lapsed attempt, and nothing from a worker without the lease", async () => {
    await enqueueRun();
    const first = await claimed("w1", 0);
    await release(first.id, "w1", first.token, at(1));
    await release(first.id, "w1", first.token, at(2));
    await claimed("w2", 2);
    const last = await claimed("w1", 2 + lapse);
    await fail(first.id, "w1", failure(first.token, false), at(3 + lapse));
    await complete(last.id, "w1", completion(last.token, "wave"), at(4 + lapse));

    expect(await history()).toEqual([
      ["claimed", 1, null],
      ["released", 1, null],
      ["claimed", 1, null],
      ["lapsed", 1, null],
      ["claimed", 2, null],
      ["completed", 2, null],
    ]);
  });

  it("names the job stopped by the other one's failure", async () => {
    await enqueueRun({ flood: FLOOD });
    const wave = await claimed("w1", 0, { ...ANY, kinds: ["wave"] });
    await fail(wave.id, "w1", failure(wave.token, false), at(1));

    const events = await eventsOf("run");
    expect(events.map((event) => [event.job_kind, event.kind])).toEqual([
      ["wave", "claimed"],
      ["wave", "failed"],
      ["flood", "stopped"],
    ]);
  });
});

describe("a run that floods a coast", () => {
  beforeEach(() => enqueueRun({ flood: FLOOD }));

  it("splits into a wave job and a flood job that two workers run at once", async () => {
    const wave = await claimed("w1", 0, { ...ANY, kinds: ["wave"] });
    const flood = await claimed("w2", 0, { ...ANY, kinds: ["flood"] });
    expect(await jobOf("wave")).toMatchObject({ id: wave.id, workerId: "w1" });
    expect(await jobOf("flood")).toMatchObject({ id: flood.id, workerId: "w2" });

    await complete(flood.id, "w2", completion(flood.token, "flood"), at(10));
    expect(await run()).toMatchObject({ status: "running", outputs: ["flood_summary"] });

    await complete(wave.id, "w1", completion(wave.token, "wave"), at(20));
    expect(await run()).toMatchObject({
      status: "completed",
      outputs: ["calculation", "flood_summary"],
      finishedAt: at(20),
    });
  });

  it("stops the queued flood job when the wave job fails for good", async () => {
    const wave = await claimed("w1", 0, { ...ANY, kinds: ["wave"] });
    await fail(wave.id, "w1", failure(wave.token, false), at(1));

    expect(await jobOf("flood")).toMatchObject({ status: "failed", availableAt: null });
    expect(await claim("w2", at(2), ANY)).toBeNull();
    expect(await run()).toMatchObject({ status: "failed" });
  });

  it("takes the lease of the running flood job when the wave job fails for good", async () => {
    const wave = await claimed("w1", 0, { ...ANY, kinds: ["wave"] });
    const flood = await claimed("w2", 0, { ...ANY, kinds: ["flood"] });
    await fail(wave.id, "w1", failure(wave.token, true), at(1));
    expect(await heartbeat(flood.id, "w2", flood.token, at(2))).toBe(true);

    const retry = await claimed("w1", 20, { ...ANY, kinds: ["wave"] });
    await fail(retry.id, "w1", failure(retry.token, false), at(21));

    expect(await heartbeat(flood.id, "w2", flood.token, at(22))).toBe(false);
    expect(await complete(flood.id, "w2", completion(flood.token, "flood"), at(23))).toBeNull();
    expect(await jobOf("flood")).toMatchObject({ status: "failed", finishedAt: at(21) });
    expect(await run()).toMatchObject({
      status: "failed",
      details: FAILED_DETAILS.program,
      error: "Simulation failed (MemoryError)",
      outputs: [],
    });
  });

  it("keeps a step's share through a bare message, and drops it at the next step", async () => {
    const flood = await claimed("w1", 0, { ...ANY, kinds: ["flood"] });
    const report = { lease_token: flood.token, message: "Corriendo" };
    await progress(flood.id, "w1", { ...report, step: "inundation", fraction: 0.42 }, at(1));
    await progress(flood.id, "w1", report, at(2));
    expect(await jobOf("flood")).toMatchObject({ step: "inundation", stepFraction: 0.42 });

    await progress(flood.id, "w1", { ...report, step: "outputs" }, at(3));
    expect(await jobOf("flood")).toMatchObject({ step: "outputs", stepFraction: null });
  });
});

describe("the queue's order", () => {
  it("hands out the watcher's forecast, then people's runs oldest first, then a check", async () => {
    await db.delete(simulation);
    await db.delete(user);
    await db.insert(user).values({ id: "u1", name: "U", email: "u@example.com" });
    const queue = (id: string, userId: string | null, checkOf: string | null, seconds: number) =>
      enqueue({ id, userId, params: INPUT, model: "forecast", checkOf }, at(seconds));
    await queue("person", "u1", null, 0);
    await queue("check", null, "person", 1);
    await queue("forecast", null, null, 2);
    await queue("later", "u1", null, 3);

    const next = async (seconds: number) => (await claim("w1", at(seconds), ANY))?.job.simulationId;
    expect(await next(10)).toBe("forecast");
    expect(await next(11)).toBe("person");
    expect(await next(12)).toBe("later");
    expect(await next(13)).toBe("check");
  });
});
