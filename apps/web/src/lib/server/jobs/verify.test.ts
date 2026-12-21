import { eq } from "drizzle-orm";
import { afterAll, beforeEach, describe, expect, it, vi } from "vitest";

import { openTestDatabase } from "../../../../test/d1.ts";
import type { CompletionReport } from "#lib/schema/job.js";
import { simulation, worker } from "#lib/server/db/schema.js";

import { complete } from "./leases.js";
import { type Accepts, claim, enqueue } from "./runs.js";
import { afterComplete, agrees, sampled } from "./verify.js";
import type { Worker } from "./workers.js";

const mocks = vi.hoisted(() => ({ env: {} as Record<string, unknown> }));
vi.mock("cloudflare:workers", () => ({ env: mocks.env }));

const { db, env, addUser, close } = await openTestDatabase();
Object.assign(mocks.env, env);
afterAll(close);

const T0 = new Date("2026-12-01T12:00:00Z");
const INPUT = { Mw: 8.4, h: 25, lat0: -12.1, lon0: -77.2, origin: "2026-12-01T11:50:00Z" };
const ACCEPTS: Accepts = { kinds: ["wave", "flood"], points: true, checks: true };

function report(distance: number): Omit<CompletionReport, "lease_token"> {
  return {
    calculation: {
      length: 220.5,
      width: 110.2,
      dislocation: 4.1,
      seismic_moment: 4.47e21,
      tsunami_warning: "Genera tsunami",
      distance_to_coast: distance,
      azimuth: 325,
      dip: 18,
      epicenter_location: "mar",
      rectangle_parameters: { L: 220.5 },
      rectangle_corners: [{ lat: -12.5, lon: -77.6 }],
    },
    travel_times: {
      arrival_times: { Callao: "2026-12-01T12:20:00Z" },
      distances: { Callao: 61.3 },
    },
    outputs: ["max_height_grid", "station_records"],
    documents: { station_records: [{ name: "Callao", max: 1.32 }], runtime: { seconds: 412 } },
  };
}

async function addWorker(id: string, ownerId: string | null): Promise<Worker> {
  const [row] = await db
    .insert(worker)
    .values({
      id,
      name: id,
      institution: "DHN",
      tokenHash: id,
      createdAt: T0,
      ownerId,
      approvedAt: T0,
    })
    .returning();
  return row;
}

/** `by` claims the next run it accepts and completes it with `distance`, as the API does. */
async function run(by: Worker, distance: number, checks = by.ownerId === null) {
  const claimed = await claim(by.id, T0, { ...ACCEPTS, checks });
  const token = claimed?.job.leaseToken ?? null;
  if (claimed === null || token === null) throw new Error(`${by.id} claimed nothing`);
  const done = await complete(
    claimed.job.id,
    by.id,
    { lease_token: token, ...report(distance) },
    T0,
  );
  if (done === null) throw new Error(`${by.id} lost ${claimed.job.id}`);
  await afterComplete(done, by, T0);
  return done;
}

const rows = () => db.select().from(simulation);
const original = async () => (await rows()).find((row) => row.id === "run");
const approved = async (id: string) =>
  (await db.query.worker.findFirst({ where: eq(worker.id, id) }))?.approvedAt ?? null;

describe("checking a lent machine", () => {
  let lent: Worker;
  let ours: Worker;

  beforeEach(async () => {
    await db.delete(simulation);
    await db.delete(worker);
    await addUser("partner").onConflictDoNothing();
    lent = await addWorker("lent", "partner");
    ours = await addWorker("zeus", null);
    await enqueue({ id: "run", userId: null, params: INPUT, model: "forecast" }, T0);
  });

  it("reruns its run on ours, which the lent machine cannot claim, and records a match", async () => {
    await run(lent, 61.3);
    const check = (await rows()).find((row) => row.id !== "run");
    expect(check).toMatchObject({ checkOf: "run", userId: null, status: "queued" });
    expect(await claim(lent.id, T0, { ...ACCEPTS, checks: false })).toBeNull();

    await run(ours, 61.3001);
    expect((await original())?.verdict).toBe("match");
    expect(await approved(lent.id)).toEqual(T0);
  });

  it("withdraws its approval when our rerun disagrees", async () => {
    await run(lent, 61.3);
    await run(ours, 75.0);
    expect((await original())?.verdict).toBe("mismatch");
    expect(await approved(lent.id)).toBeNull();
  });

  it("leaves runs of ours unchecked", async () => {
    await run(ours, 61.3);
    expect(await rows()).toHaveLength(1);
  });
});

describe("the sample of a lent machine's runs", () => {
  it.each([
    [1, true],
    [3, true],
    [4, false],
    [9, false],
    [10, true],
    [11, false],
    [20, true],
  ])("checks its run number %i: %s", (nth, checked) => {
    expect(sampled(nth)).toBe(checked);
  });
});

describe("comparing results", () => {
  it.each([
    ["numbers within a thousandth of their size", { a: 1000 }, { a: 1000.9 }, true],
    ["numbers beyond it", { a: 1000 }, { a: 1001.1 }, false],
    ["small numbers within a thousandth", 0.0001, 0.0009, true],
    ["a missing key", { a: 1, b: 2 }, { a: 1 }, false],
    ["keys in another order", { a: 1, b: [2, "x"] }, { b: [2, "x"], a: 1 }, true],
    ["arrays of another length", [1, 2], [1, 2, 3], false],
    ["a different string", { w: "Genera tsunami" }, { w: "No genera tsunami" }, false],
    ["null against a number", { a: null }, { a: 0 }, false],
  ])("%s", (_, a, b, same) => {
    expect(agrees(a, b)).toBe(same);
  });
});
