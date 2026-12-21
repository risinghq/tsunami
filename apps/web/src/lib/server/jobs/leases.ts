import { and, eq, sql } from "drizzle-orm";

import type { CompletionReport, FailureReport, JobKind, ProgressReport } from "#lib/schema/job.js";
import { db } from "#lib/server/db/index.js";
import { type Job, job, simulation } from "#lib/server/db/schema.js";

import { record } from "./events.js";
import { type Claimed, LEASE_SECONDS, MAX_ATTEMPTS } from "./runs.js";
import { COMPLETED_DETAILS, FAILED_DETAILS, settle, stopUnfinished } from "./settle.js";

/**
 * What a worker does with a job it claimed. Every write names the lease token, so a worker whose
 * lease another claim took over changes nothing.
 */

/** Seconds before attempt N's transient failure runs again: 15, 30, 60. */
function retryBackoffSeconds(attempt: number): number {
  return 15 * 2 ** (attempt - 1);
}

/** The lease `workerId` holds on job `id` under `token`. */
function held(id: string, workerId: string, token: string) {
  return and(
    eq(job.id, id),
    eq(job.workerId, workerId),
    eq(job.leaseToken, token),
    eq(job.status, "running"),
  );
}

/** The job `id`, while `workerId` holds its lease under `token`. */
export function heldJob(id: string, workerId: string, token: string): Promise<Job | undefined> {
  return db.query.job.findFirst({ where: held(id, workerId, token) });
}

/** The running job `id` under lease `token`, for an upload URL that carries only the token. */
export function leasedJob(id: string, token: string): Promise<Job | undefined> {
  return db.query.job.findFirst({
    where: and(eq(job.id, id), eq(job.leaseToken, token), eq(job.status, "running")),
  });
}

/** The run of job `id`, written only while `workerId` holds its lease under `token`. */
function heldRunOf(id: string, workerId: string, token: string, kind?: JobKind) {
  return sql`exists (select 1 from ${job} where ${and(
    held(id, workerId, token),
    eq(job.simulationId, simulation.id),
    kind ? eq(job.kind, kind) : undefined,
  )})`;
}

/** Extend the lease. False when the worker no longer holds it. */
export async function heartbeat(
  id: string,
  workerId: string,
  token: string,
  now: Date,
): Promise<boolean> {
  const rows = await db
    .update(job)
    .set({ leaseExpiresAt: new Date(now.getTime() + LEASE_SECONDS * 1000) })
    .where(held(id, workerId, token))
    .returning({ id: job.id });
  return rows.length > 0;
}

/** Record one progress update. False when the worker no longer holds the lease. */
export async function progress(
  id: string,
  workerId: string,
  report: ProgressReport,
  now: Date,
): Promise<boolean> {
  const current = await heldJob(id, workerId, report.lease_token);
  if (!current) return false;
  const mine = held(id, workerId, report.lease_token);
  const step = report.step ?? undefined;
  if (step !== undefined && step !== current.step) await record("step", mine, now, { step });
  const results = {
    ...(report.calculation ? { calculation: report.calculation } : {}),
    ...(report.travel_times ? { travelTimes: report.travel_times } : {}),
  };
  const update = db
    .update(job)
    .set({
      details: report.message,
      // Drizzle leaves a column alone when its value is undefined.
      step,
      stepIndex: report.step_index ?? undefined,
      totalSteps: report.total_steps ?? undefined,
      // A step that reports no share must not keep the share of the step before it.
      stepFraction: step === undefined ? undefined : (report.fraction ?? null),
    })
    .where(mine)
    .returning({ id: job.id });
  const settled = settle(current.simulationId);
  // Only the wave job computes the figures the run keeps.
  const [rows] = Object.keys(results).length
    ? await db.batch([
        update,
        db
          .update(simulation)
          .set(results)
          .where(
            and(
              eq(simulation.id, current.simulationId),
              heldRunOf(id, workerId, report.lease_token, "wave"),
            ),
          ),
        settled,
      ])
    : await db.batch([update, settled]);
  return rows.length > 0;
}

/**
 * Record the finished job and end its lease: its outputs join the run's, and a wave job's figures
 * become the run's. Null when the worker no longer holds the lease.
 */
export async function complete(
  id: string,
  workerId: string,
  report: CompletionReport,
  now: Date,
): Promise<Claimed | null> {
  const current = await heldJob(id, workerId, report.lease_token);
  if (!current) return null;
  const wave = current.kind === "wave";
  const mine = held(id, workerId, report.lease_token);
  const [, , rows, , [run]] = await db.batch([
    record("completed", mine, now),
    db
      .update(simulation)
      .set({
        ...(wave ? { calculation: report.calculation, travelTimes: report.travel_times } : {}),
        outputs: sql`(select json_group_array(value) from (select value from json_each(${simulation.outputs}) union select value from json_each(${JSON.stringify(report.outputs)})))`,
        documents: sql`json_patch(${simulation.documents}, ${JSON.stringify(report.documents)})`,
      })
      .where(
        and(eq(simulation.id, current.simulationId), heldRunOf(id, workerId, report.lease_token)),
      ),
    db
      .update(job)
      .set({
        status: "completed",
        details: COMPLETED_DETAILS,
        finishedAt: now,
        leaseToken: null,
        leaseExpiresAt: null,
      })
      .where(mine)
      .returning(),
    settle(current.simulationId),
    db.select().from(simulation).where(eq(simulation.id, current.simulationId)),
  ]);
  return rows.length > 0 ? { job: rows[0], simulation: run } : null;
}

/**
 * Queue the job again for a worker that is shutting down. The attempt does not count, so deploys
 * cannot use up a long job's attempts. Returns whether the worker still held the lease.
 */
export async function release(
  id: string,
  workerId: string,
  token: string,
  now: Date,
): Promise<boolean> {
  const current = await heldJob(id, workerId, token);
  if (!current) return false;
  const [, rows] = await db.batch([
    record("released", held(id, workerId, token), now),
    db
      .update(job)
      .set({
        status: "queued",
        details: "Waiting for the worker to restart",
        attempt: sql`${job.attempt} - 1`,
        availableAt: now,
        leaseToken: null,
        leaseExpiresAt: null,
      })
      .where(held(id, workerId, token))
      .returning({ id: job.id }),
    settle(current.simulationId),
  ]);
  return rows.length > 0;
}

/**
 * End the attempt with an error. A transient error runs again after a backoff while attempts
 * last. Users see only the error type and the step, since messages carry server paths; the job's
 * event keeps the message and the traceback. A job that fails for good stops the run's other jobs.
 * Returns null when the worker no longer holds the lease.
 */
export async function fail(
  id: string,
  workerId: string,
  report: FailureReport,
  now: Date,
): Promise<{ will_retry: boolean } | null> {
  const current = await heldJob(id, workerId, report.lease_token);
  if (!current) return null;
  const willRetry = report.transient && current.attempt < MAX_ATTEMPTS;
  const ended = willRetry
    ? {
        status: "queued" as const,
        details: `Retrying after transient error (${report.error_type})`,
        availableAt: new Date(now.getTime() + retryBackoffSeconds(current.attempt) * 1000),
      }
    : {
        status: "failed" as const,
        details: report.transient ? FAILED_DETAILS.infrastructure : FAILED_DETAILS.program,
        error:
          current.step === null
            ? `Simulation failed (${report.error_type})`
            : `Simulation failed at step '${current.step}' (${report.error_type})`,
        finishedAt: now,
      };
  const mine = held(id, workerId, report.lease_token);
  const event = record(willRetry ? "retried" : "failed", mine, now, {
    errorType: report.error_type,
    message: report.message,
    traceback: report.traceback,
  });
  const update = db
    .update(job)
    .set({ ...ended, leaseToken: null, leaseExpiresAt: null })
    .where(mine)
    .returning({ id: job.id });
  const [, rows] = willRetry
    ? await db.batch([event, update, settle(current.simulationId)])
    : await db.batch([
        event,
        update,
        ...stopUnfinished(now, current.simulationId),
        settle(current.simulationId),
      ]);
  return rows.length > 0 ? { will_retry: willRetry } : null;
}
