import { and, eq, inArray, type SQL, sql } from "drizzle-orm";

import { db } from "#lib/server/db/index.js";
import { job, simulation } from "#lib/server/db/schema.js";

import { record } from "./events.js";

/**
 * A run's status, details, error and times sum up its jobs. `settle` recomputes them in one
 * statement after every change to a job, so two jobs that finish together cannot leave a stale
 * sum.
 */

/**
 * What the person who ran a failed run reads, by why its job failed. A worker reports an error
 * that a retry cannot fix as not transient.
 */
export const FAILED_DETAILS = {
  program:
    "Un error del programa detuvo el cálculo. Si lo repite con los mismos datos, lo más probable es que vuelva a fallar.",
  infrastructure: "El servidor de cálculo falló en cada intento. Intente de nuevo en unos minutos.",
  lost: "El equipo que hacía el cálculo dejó de responder. Intente de nuevo en unos minutos.",
} as const;
export const COMPLETED_DETAILS = "Simulation completed";
const STOPPED_DETAILS = "Stopped because another part of the run failed";

/** A condition on the jobs of the simulation row an UPDATE is writing. */
function anyJob(condition: SQL): SQL {
  return sql`exists (select 1 from ${job} where ${job.simulationId} = ${simulation.id} and ${condition})`;
}

function jobValue(column: SQL, condition: SQL, order: SQL = sql`1`): SQL {
  return sql`(select ${column} from ${job} where ${job.simulationId} = ${simulation.id} and ${condition} order by ${order} limit 1)`;
}

const FAILED = anyJob(sql`${job.status} = 'failed'`);
const DONE = sql`not ${anyJob(sql`${job.status} <> 'completed'`)}`;
const RUNNING = anyJob(sql`${job.status} = 'running'`);
// The job that failed the run carries an error; a job stopped because of it carries none.
const FAILURE = sql`${job.status} = 'failed' and ${job.error} is not null`;

/** Recompute the status, details, error and times of runs `simulationIds` from their jobs. */
export function settle(...simulationIds: string[]) {
  return db
    .update(simulation)
    .set({
      status: sql`case when ${FAILED} then 'failed' when ${DONE} then 'completed' when ${RUNNING} then 'running' else 'queued' end`,
      // The wave job comes first, since a user waits on it; the flood job adds the coast.
      details: sql`case when ${FAILED} then ${jobValue(sql`${job.details}`, FAILURE, sql`${job.finishedAt}`)} when ${DONE} then ${COMPLETED_DETAILS} else ${jobValue(sql`${job.details}`, sql`${job.status} <> 'completed'`, sql`${job.kind} = 'wave' desc`)} end`,
      error: jobValue(sql`${job.error}`, FAILURE, sql`${job.finishedAt}`),
      startedAt: sql`(select min(${job.startedAt}) from ${job} where ${job.simulationId} = ${simulation.id})`,
      finishedAt: sql`case when ${FAILED} or ${DONE} then (select max(${job.finishedAt}) from ${job} where ${job.simulationId} = ${simulation.id}) end`,
    })
    .where(inArray(simulation.id, simulationIds));
}

/**
 * The statements that stop the unfinished jobs of those runs that have a failed job; nothing would
 * use their result.
 * The worker of a running one loses its lease, so its next call gets 409 and it stops.
 */
export function stopUnfinished(now: Date, ...simulationIds: string[]) {
  const failedRuns = db
    .select({ id: job.simulationId })
    .from(job)
    .where(and(inArray(job.simulationId, simulationIds), eq(job.status, "failed")));
  const unfinished = and(
    inArray(job.simulationId, failedRuns),
    inArray(job.status, ["queued", "running"]),
  );
  return [
    record("stopped", unfinished, now),
    db
      .update(job)
      .set({
        status: "failed",
        details: STOPPED_DETAILS,
        availableAt: null,
        finishedAt: now,
        leaseToken: null,
        leaseExpiresAt: null,
      })
      .where(unfinished),
  ] as const;
}
