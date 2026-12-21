import { randomUUID } from "node:crypto";

import { and, asc, eq, inArray, isNull, lt, lte, or, sql } from "drizzle-orm";

import { type JobKind, kindsOf } from "#lib/schema/job.js";
import { db } from "#lib/server/db/index.js";
import {
  type Job,
  job,
  type NewSimulation,
  type Simulation,
  simulation,
} from "#lib/server/db/schema.js";

import { record } from "./events.js";
import { FAILED_DETAILS, settle, stopUnfinished } from "./settle.js";

/**
 * The queue of runs. A run is a `simulation` row and the jobs it splits into: a wave job, and a
 * flood job when the input floods a coast. The two run in parallel on different workers.
 *
 * A job is `queued` until a worker claims it, `running` while a worker holds its lease
 * (leases.ts), then `completed` or `failed`. Nothing runs on a timer: each claim first fails the
 * lapsed leases that have no attempts left, then may take over a lapsed lease that has.
 */

/** A remote worker heartbeats over the internet, so the lease allows a few missed beats. */
export const LEASE_SECONDS = 120;
export const MAX_ATTEMPTS = 3;
const LAPSED_ERROR = "Simulation stopped without reporting a result";

/** Queue a run and its jobs. They are claimable at once. */
export async function enqueue(
  row: Pick<NewSimulation, "id" | "userId" | "params" | "model" | "checkOf">,
  now: Date,
): Promise<void> {
  const jobs = kindsOf(row.params).map((kind) => ({
    id: randomUUID(),
    simulationId: row.id,
    kind,
    status: "queued" as const,
    availableAt: now,
    createdAt: now,
  }));
  await db.batch([
    db.insert(simulation).values({ ...row, status: "queued", createdAt: now }),
    db.insert(job).values(jobs),
  ]);
}

/** Fail every lapsed lease whose job has used all its attempts. */
async function failLapsed(now: Date): Promise<void> {
  const spent = and(
    eq(job.status, "running"),
    lt(job.leaseExpiresAt, now),
    sql`${job.attempt} >= ${MAX_ATTEMPTS}`,
  );
  const [, lapsed] = await db.batch([
    record("lapsed", spent, now),
    db
      .update(job)
      .set({
        status: "failed",
        details: FAILED_DETAILS.lost,
        error: LAPSED_ERROR,
        finishedAt: now,
        leaseToken: null,
        leaseExpiresAt: null,
      })
      .where(spent)
      .returning({ simulationId: job.simulationId }),
  ]);
  const runs = lapsed.map(({ simulationId }) => simulationId);
  if (runs.length > 0) await db.batch([...stopUnfinished(now, ...runs), settle(...runs)]);
}

/** What a worker may take: the kinds of job it runs, and checks that recompute another's run. */
export type Accepts = { kinds: readonly JobKind[]; checks: boolean };

export type Claimed = { job: Job; simulation: Simulation };

/** What a worker computes a `kind` job of a run with `params` from: only a flood reads the coast. */
export function inputOf(kind: JobKind, params: Simulation["params"]) {
  const { flood, ...wave } = params;
  return kind === "flood" ? { ...wave, flood } : wave;
}

/** The oldest job a worker that `accepts` may claim at `now`, as a subquery. */
function claimable(now: Date, { kinds, checks }: Accepts) {
  return db
    .select({ id: job.id })
    .from(job)
    .innerJoin(simulation, eq(simulation.id, job.simulationId))
    .where(
      and(
        inArray(job.kind, [...kinds]),
        or(
          and(eq(job.status, "queued"), lte(job.availableAt, now)),
          and(
            eq(job.status, "running"),
            lt(job.leaseExpiresAt, now),
            lt(job.attempt, MAX_ATTEMPTS),
          ),
        ),
        checks ? undefined : isNull(simulation.checkOf),
      ),
    )
    .orderBy(urgency, asc(job.createdAt))
    .limit(1);
}

/**
 * Which run goes first: a forecast the quake watcher queued for a real earthquake, then a person's
 * run, then a check of a lent machine. Only the watcher queues a run with no user that checks
 * nothing.
 */
const urgency = sql`case
  when ${simulation.checkOf} is not null then 2
  when ${simulation.userId} is not null then 1
  else 0 end`;

/**
 * Lease the oldest claimable job to `workerId`, or return null when none is. A worker that may not
 * verify skips checks.
 */
export async function claim(
  workerId: string,
  now: Date,
  accepts: Accepts,
): Promise<Claimed | null> {
  await failLapsed(now);
  const next = inArray(job.id, claimable(now, accepts));
  const [, rows] = await db.batch([
    record("lapsed", and(next, eq(job.status, "running")), now),
    db
      .update(job)
      .set({
        status: "running",
        details: "Simulation worker started",
        // An attempt starts over, so a failure before its first step must not name the last one's.
        step: null,
        stepIndex: null,
        stepFraction: null,
        error: null,
        finishedAt: null,
        attempt: sql`${job.attempt} + 1`,
        availableAt: null,
        leaseToken: randomUUID(),
        leaseExpiresAt: new Date(now.getTime() + LEASE_SECONDS * 1000),
        workerId,
        startedAt: sql`coalesce(${job.startedAt}, ${now.getTime()})`,
      })
      .where(next)
      .returning(),
  ]);
  const claimed = rows.at(0);
  if (claimed === undefined) return null;
  const [, , [run]] = await db.batch([
    record("claimed", eq(job.id, claimed.id), now),
    settle(claimed.simulationId),
    db.select().from(simulation).where(eq(simulation.id, claimed.simulationId)),
  ]);
  return { job: claimed, simulation: run };
}
