import { asc, eq, type SQL, sql } from "drizzle-orm";

import type { JobEventKind } from "#lib/schema/job.js";
import { db } from "#lib/server/db/index.js";
import { job, jobEvent, worker } from "#lib/server/db/schema.js";

/**
 * The history of each job: one row per change, never updated. The job row keeps only its latest
 * attempt, so this is where an earlier attempt's worker, step and error stay readable. Error
 * messages and tracebacks carry server paths, so only admins may read them.
 */

type EventFacts = { step?: string; errorType?: string; message?: string; traceback?: string };

/**
 * Record `kind` for each job that matches `where`, as the job row stands. Batch it before the
 * update it describes, under the same condition: the row then still names the attempt, worker and
 * step that ended, and a worker that lost its lease records nothing.
 */
export function record(
  kind: JobEventKind,
  where: SQL | undefined,
  now: Date,
  facts: EventFacts = {},
) {
  return db.insert(jobEvent).select(
    db
      .select({
        id: sql<number>`null`.as("id"),
        jobId: job.id,
        kind: sql<JobEventKind>`${kind}`.as("kind"),
        attempt: job.attempt,
        workerId: job.workerId,
        revision: worker.revision,
        step: sql<string | null>`coalesce(${facts.step ?? null}, ${job.step})`.as("step"),
        errorType: sql<string | null>`${facts.errorType ?? null}`.as("error_type"),
        message: sql<string | null>`${facts.message ?? null}`.as("message"),
        traceback: sql<string | null>`${facts.traceback ?? null}`.as("traceback"),
        createdAt: sql<Date>`${now.getTime()}`.as("created_at"),
      })
      .from(job)
      .leftJoin(worker, eq(worker.id, job.workerId))
      .where(where),
  );
}

/** Every event of run `simulationId`, oldest first, with the job and the worker it names. */
export function eventsOf(simulationId: string) {
  return db
    .select({
      id: jobEvent.id,
      job_id: jobEvent.jobId,
      job_kind: job.kind,
      kind: jobEvent.kind,
      attempt: jobEvent.attempt,
      worker_name: worker.name,
      revision: jobEvent.revision,
      step: jobEvent.step,
      error_type: jobEvent.errorType,
      message: jobEvent.message,
      traceback: jobEvent.traceback,
      created_at: jobEvent.createdAt,
    })
    .from(jobEvent)
    .innerJoin(job, eq(job.id, jobEvent.jobId))
    .leftJoin(worker, eq(worker.id, jobEvent.workerId))
    .where(eq(job.simulationId, simulationId))
    .orderBy(asc(jobEvent.id));
}
