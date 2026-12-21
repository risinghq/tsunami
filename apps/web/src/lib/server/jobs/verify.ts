import { randomUUID } from "node:crypto";

import { and, count, eq, isNull } from "drizzle-orm";

import type { Verdict } from "#lib/schema/job.js";
import { db } from "#lib/server/db/index.js";
import { job, type Simulation, simulation, worker } from "#lib/server/db/schema.js";

import { outputSpec } from "./output-specs.js";
import { type Claimed, enqueue } from "./runs.js";
import type { Worker } from "./workers.js";

/**
 * A lent machine's results are checked by running a sample of its runs again on a machine of
 * ours. Ours are the workers an admin code enrolled, so they have no owner. A check is a run with
 * no user and `checkOf` naming the original; when it completes, the original gets a verdict, and
 * a mismatch sends the lent machine back to waiting for approval. Grids in R2 are not compared:
 * the calculation, travel times and documents carry the figures users read.
 */

/** A lent machine's first runs are all checked, then every tenth. */
const CHECK_FIRST = 3;
const CHECK_EVERY = 10;
/** Machines differ in floating point, so numbers agree within this share of their size. */
const TOLERANCE = 1e-3;
/** Documents that describe the machine rather than the result. */
const MACHINE_DOCUMENTS = new Set(["runtime"]);

/** Whether `worker` runs on our side and so may take checks. */
export function verifies(caller: Worker): boolean {
  return caller.ownerId === null;
}

/** Whether two JSON values carry the same result, with numbers compared within TOLERANCE. */
export function agrees(a: unknown, b: unknown): boolean {
  if (typeof a === "number" && typeof b === "number") {
    return Math.abs(a - b) <= TOLERANCE * Math.max(1, Math.abs(a), Math.abs(b));
  }
  if (Array.isArray(a) || Array.isArray(b)) {
    return (
      Array.isArray(a) &&
      Array.isArray(b) &&
      a.length === b.length &&
      a.every((item, index) => agrees(item, b[index]))
    );
  }
  if (typeof a === "object" && typeof b === "object" && a !== null && b !== null) {
    const left = new Map<string, unknown>(Object.entries(a));
    const right = new Map<string, unknown>(Object.entries(b));
    return (
      left.size === right.size &&
      [...left].every(([key, value]) => right.has(key) && agrees(value, right.get(key)))
    );
  }
  return a === b;
}

/** The wave job's share of a run, which is all a check reruns. */
function result(run: Simulation) {
  const wave = (name: string) => outputSpec(name)?.job === "wave";
  const documents = Object.fromEntries(
    Object.entries(run.documents).filter(([name]) => wave(name) && !MACHINE_DOCUMENTS.has(name)),
  );
  return {
    calculation: run.calculation,
    travelTimes: run.travelTimes,
    outputs: run.outputs.filter(wave).sort(),
    documents,
  };
}

/** Whether a lent machine's Nth completed run is checked. */
export function sampled(nth: number): boolean {
  return nth <= CHECK_FIRST || nth % CHECK_EVERY === 0;
}

/** How many wave jobs of users' runs `workerId` has completed. */
async function completedBy(workerId: string): Promise<number> {
  const [row] = await db
    .select({ n: count() })
    .from(job)
    .innerJoin(simulation, eq(simulation.id, job.simulationId))
    .where(
      and(
        eq(job.workerId, workerId),
        eq(job.kind, "wave"),
        eq(job.status, "completed"),
        isNull(simulation.checkOf),
      ),
    );
  return row.n;
}

/** Give the original of `check` its verdict; a mismatch withdraws its machine's approval. */
async function judge(check: Simulation, originalId: string): Promise<void> {
  const original = await db.query.simulation.findFirst({
    where: eq(simulation.id, originalId),
    with: { jobs: { where: and(eq(job.kind, "wave"), eq(job.status, "completed")) } },
  });
  const wave = original?.jobs.at(0);
  if (original === undefined || wave === undefined) return;
  const verdict: Verdict = agrees(result(original), result(check)) ? "match" : "mismatch";
  await db.update(simulation).set({ verdict }).where(eq(simulation.id, original.id));
  if (verdict === "mismatch" && wave.workerId !== null) {
    await db.update(worker).set({ approvedAt: null }).where(eq(worker.id, wave.workerId));
  }
}

/**
 * Act on a wave job `caller` just completed: judge its run when that is a check, or queue a check
 * when a lent machine ran it and it falls in the sample. A check reruns the wave only.
 */
export async function afterComplete(
  { job: done, simulation: run }: Claimed,
  caller: Worker,
  now: Date,
): Promise<void> {
  if (done.kind !== "wave") return;
  if (run.checkOf !== null) {
    await judge(run, run.checkOf);
    return;
  }
  if (verifies(caller) || !sampled(await completedBy(caller.id))) return;
  const { flood: _flood, ...params } = run.params;
  await enqueue({ id: randomUUID(), userId: null, params, model: run.model, checkOf: run.id }, now);
}
