import { randomUUID } from "node:crypto";

import { and, asc, eq, inArray, isNull, lt, lte, or, type SQL, sql } from "drizzle-orm";

import type {
  CompletionReport,
  FailureReport,
  FloodClaims,
  ProgressReport,
} from "#lib/schema/job.js";
import { db } from "#lib/server/db/index.js";
import { type NewSimulation, type Simulation, simulation } from "#lib/server/db/schema.js";

/**
 * The life of a run, kept in its `simulation` row. A row is `queued` until a worker claims it,
 * `running` while a worker holds its lease, then `completed` or `failed`. Every write a worker
 * makes names its lease token, so a worker whose lease another claim took over changes nothing.
 * Nothing runs on a timer: each claim first fails the lapsed leases that have no attempts left,
 * then may take over a lapsed lease that has.
 */

/** A remote worker heartbeats over the internet, so the lease allows a few missed beats. */
export const LEASE_SECONDS = 120;
const MAX_ATTEMPTS = 3;
const FAILED_DETAILS = "Pipeline failed - check error logs";
const LAPSED_ERROR = "Simulation stopped without reporting a result";

/** Seconds before attempt N's transient failure runs again: 15, 30, 60. */
function retryBackoffSeconds(attempt: number): number {
  return 15 * 2 ** (attempt - 1);
}

/** Queue a run. It is claimable at once. */
export async function enqueue(
  row: Pick<NewSimulation, "id" | "userId" | "params" | "model" | "checkOf">,
  now: Date,
): Promise<void> {
  await db
    .insert(simulation)
    .values({ ...row, status: "queued", availableAt: now, createdAt: now });
}

/** Fail every lapsed lease whose run has used all its attempts. */
async function failLapsed(now: Date): Promise<void> {
  await db
    .update(simulation)
    .set({
      status: "failed",
      details: FAILED_DETAILS,
      error: LAPSED_ERROR,
      finishedAt: now,
      leaseToken: null,
      leaseExpiresAt: null,
    })
    .where(
      and(
        eq(simulation.status, "running"),
        lt(simulation.leaseExpiresAt, now),
        sql`${simulation.attempt} >= ${MAX_ATTEMPTS}`,
      ),
    );
}

/**
 * What a worker may take: runs with custom points, checks that recompute another's run, and runs
 * that flood a coast.
 */
export type Accepts = { points: boolean; checks: boolean; floods: FloodClaims };

const flood = sql`json_extract(${simulation.params}, '$.flood')`;
const FLOOD_FILTER: Record<FloodClaims, SQL | undefined> = {
  none: sql`${flood} is null`,
  also: undefined,
  only: sql`${flood} is not null`,
};

/**
 * Lease the oldest claimable run to `workerId`, or return null when none is. A worker that cannot
 * report custom points skips the runs that have them; one that may not verify skips checks.
 */
export async function claim(
  workerId: string,
  now: Date,
  { points, checks, floods }: Accepts,
): Promise<Simulation | null> {
  await failLapsed(now);
  const next = db
    .select({ id: simulation.id })
    .from(simulation)
    .where(
      and(
        or(
          and(eq(simulation.status, "queued"), lte(simulation.availableAt, now)),
          and(
            eq(simulation.status, "running"),
            lt(simulation.leaseExpiresAt, now),
            lt(simulation.attempt, MAX_ATTEMPTS),
          ),
        ),
        points
          ? undefined
          : sql`coalesce(json_array_length(${simulation.params}, '$.points'), 0) = 0`,
        checks ? undefined : isNull(simulation.checkOf),
        FLOOD_FILTER[floods],
      ),
    )
    .orderBy(asc(simulation.createdAt))
    .limit(1);
  const [row] = await db
    .update(simulation)
    .set({
      status: "running",
      details: "Simulation worker started",
      error: null,
      finishedAt: null,
      attempt: sql`${simulation.attempt} + 1`,
      availableAt: null,
      leaseToken: randomUUID(),
      leaseExpiresAt: new Date(now.getTime() + LEASE_SECONDS * 1000),
      workerId,
      startedAt: sql`coalesce(${simulation.startedAt}, ${now.getTime()})`,
    })
    .where(inArray(simulation.id, next))
    .returning();
  return row ?? null;
}

/** The lease `workerId` holds on run `id` under `token`. */
function held(id: string, workerId: string, token: string) {
  return and(
    eq(simulation.id, id),
    eq(simulation.workerId, workerId),
    eq(simulation.leaseToken, token),
    eq(simulation.status, "running"),
  );
}

/** The run `id`, while `workerId` holds its lease under `token`. */
export function heldRun(
  id: string,
  workerId: string,
  token: string,
): Promise<Simulation | undefined> {
  return db.query.simulation.findFirst({ where: held(id, workerId, token) });
}

/** The running run `id` under lease `token`, for an upload URL that carries only the token. */
export function leasedRun(id: string, token: string): Promise<Simulation | undefined> {
  return db.query.simulation.findFirst({
    where: and(
      eq(simulation.id, id),
      eq(simulation.leaseToken, token),
      eq(simulation.status, "running"),
    ),
  });
}

/** Extend the lease. False when the worker no longer holds it. */
export async function heartbeat(
  id: string,
  workerId: string,
  token: string,
  now: Date,
): Promise<boolean> {
  const rows = await db
    .update(simulation)
    .set({ leaseExpiresAt: new Date(now.getTime() + LEASE_SECONDS * 1000) })
    .where(held(id, workerId, token))
    .returning({ id: simulation.id });
  return rows.length > 0;
}

/** Record one progress update. False when the worker no longer holds the lease. */
export async function progress(
  id: string,
  workerId: string,
  report: ProgressReport,
): Promise<boolean> {
  const rows = await db
    .update(simulation)
    .set({
      details: report.message,
      // Drizzle leaves a column alone when its value is undefined.
      step: report.step ?? undefined,
      stepIndex: report.step_index ?? undefined,
      totalSteps: report.total_steps ?? undefined,
      // A step that reports no share must not keep the share of the step before it.
      stepFraction: typeof report.step === "string" ? (report.fraction ?? null) : undefined,
      ...(report.calculation ? { calculation: report.calculation } : {}),
      ...(report.travel_times ? { travelTimes: report.travel_times } : {}),
    })
    .where(held(id, workerId, report.lease_token))
    .returning({ id: simulation.id });
  return rows.length > 0;
}

/** Record the finished run and end the lease. Null when the worker no longer holds it. */
export async function complete(
  id: string,
  workerId: string,
  report: CompletionReport,
  now: Date,
): Promise<Simulation | null> {
  const rows = await db
    .update(simulation)
    .set({
      status: "completed",
      details: "Simulation completed",
      calculation: report.calculation,
      travelTimes: report.travel_times,
      outputs: report.outputs,
      documents: report.documents,
      finishedAt: now,
      leaseToken: null,
      leaseExpiresAt: null,
    })
    .where(held(id, workerId, report.lease_token))
    .returning();
  return rows.at(0) ?? null;
}

/**
 * Queue the run again for a worker that is shutting down. The attempt does not count, so deploys
 * cannot use up a long run's attempts. Returns whether the worker still held the lease.
 */
export async function release(
  id: string,
  workerId: string,
  token: string,
  now: Date,
): Promise<boolean> {
  const rows = await db
    .update(simulation)
    .set({
      status: "queued",
      details: "Waiting for the worker to restart",
      attempt: sql`${simulation.attempt} - 1`,
      availableAt: now,
      leaseToken: null,
      leaseExpiresAt: null,
    })
    .where(held(id, workerId, token))
    .returning({ id: simulation.id });
  return rows.length > 0;
}

/**
 * End the attempt with an error. A transient error runs again after a backoff while attempts
 * last. Users see only the error type and the step, since messages carry server paths. Returns
 * null when the worker no longer holds the lease.
 */
export async function fail(
  id: string,
  workerId: string,
  report: FailureReport,
  now: Date,
): Promise<{ will_retry: boolean } | null> {
  const run = await heldRun(id, workerId, report.lease_token);
  if (!run) return null;
  const willRetry = report.transient && run.attempt < MAX_ATTEMPTS;
  const ended = willRetry
    ? {
        status: "queued" as const,
        details: `Retrying after transient error (${report.error_type})`,
        availableAt: new Date(now.getTime() + retryBackoffSeconds(run.attempt) * 1000),
      }
    : {
        status: "failed" as const,
        details: FAILED_DETAILS,
        error:
          run.step === null
            ? `Simulation failed (${report.error_type})`
            : `Simulation failed at step '${run.step}' (${report.error_type})`,
        finishedAt: now,
      };
  const rows = await db
    .update(simulation)
    .set({ ...ended, leaseToken: null, leaseExpiresAt: null })
    .where(held(id, workerId, report.lease_token))
    .returning({ id: simulation.id });
  return rows.length > 0 ? { will_retry: willRetry } : null;
}
