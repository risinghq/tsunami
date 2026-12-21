import { and, desc, eq, gt, isNull, sql } from "drizzle-orm";

import { db } from "#lib/server/db/index.js";
import { enrollment, job, simulation, user, worker } from "#lib/server/db/schema.js";
import { currentJob } from "#lib/simulation-status.js";

import { eventsOf } from "./events.js";
import { newestRelease } from "./releases.js";
import { inputOf } from "./runs.js";
import type { Worker } from "./workers.js";

/** What the machines and admin pages show of the workers, their codes and the queue. */

const DAY_MS = 86_400_000;
const ONLINE_MS = 60_000;
const RECENT_JOBS = 20;

const iso = (date: Date | null) => date?.toISOString() ?? null;

const lastSeen = (row: Worker) => row.lastSeenAt?.getTime() ?? 0;

/**
 * The enrolled workers, every one or those `ownerId` lent, with the jobs each holds: active ones
 * by last signal, revoked ones last.
 */
async function workerList(now: Date, ownerId?: string) {
  const [rows, running] = await Promise.all([
    db
      .select({ worker, ownerEmail: user.email })
      .from(worker)
      .leftJoin(user, eq(worker.ownerId, user.id))
      .where(ownerId === undefined ? undefined : eq(worker.ownerId, ownerId)),
    db
      .select({ job, model: simulation.model })
      .from(job)
      .innerJoin(simulation, eq(job.simulationId, simulation.id))
      .where(eq(job.status, "running")),
  ]);
  rows.sort(
    ({ worker: a }, { worker: b }) =>
      Number(a.revokedAt !== null) - Number(b.revokedAt !== null) || lastSeen(b) - lastSeen(a),
  );
  return rows.map(({ worker: row, ownerEmail }) => ({
    worker_id: row.id,
    name: row.name,
    institution: row.institution,
    owner_email: ownerEmail,
    created_at: row.createdAt.toISOString(),
    approved_at: iso(row.approvedAt),
    last_seen_at: iso(row.lastSeenAt),
    revoked_at: iso(row.revokedAt),
    revision: row.revision,
    online: row.revokedAt === null && lastSeen(row) > now.getTime() - ONLINE_MS,
    jobs: running
      .filter(({ job: held }) => held.workerId === row.id)
      .map(({ job: held, model }) => ({
        job_id: held.id,
        kind: held.kind,
        simulation_id: held.simulationId,
        model,
        step: held.step,
        started_at: iso(held.startedAt),
      })),
  }));
}

/** Codes no worker has used yet and that have not expired: every one, or those `userId` issued. */
async function openEnrollments(now: Date, userId?: string) {
  const rows = await db
    .select()
    .from(enrollment)
    .where(
      and(
        isNull(enrollment.workerId),
        gt(enrollment.expiresAt, now),
        userId === undefined ? undefined : eq(enrollment.createdBy, userId),
      ),
    )
    .orderBy(desc(enrollment.createdAt));
  return rows.map((row) => ({
    id: row.id,
    institution: row.institution,
    created_at: row.createdAt.toISOString(),
    expires_at: row.expiresAt.toISOString(),
  }));
}

/** A run waits for a worker while one of its jobs is queued and claimable. */
const WAITING = sql`exists (select 1 from ${job} where ${job.simulationId} = ${simulation.id} and ${job.status} = 'queued' and ${job.availableAt} is not null)`;

async function queueCounts(now: Date) {
  const dayAgo = now.getTime() - DAY_MS;
  const [row] = await db
    .select({
      queued: sql<number>`count(*) filter (where ${WAITING})`,
      running: sql<number>`count(*) filter (where ${simulation.status} = 'running')`,
      completed: sql<number>`count(*) filter (where ${simulation.status} = 'completed' and ${simulation.finishedAt} > ${dayAgo})`,
      failed: sql<number>`count(*) filter (where ${simulation.status} = 'failed' and ${simulation.finishedAt} > ${dayAgo})`,
      oldest: sql<number | null>`min(case when ${WAITING} then ${simulation.createdAt} end)`,
    })
    .from(simulation);
  return {
    queued: row.queued,
    running: row.running,
    completed_last_day: row.completed,
    failed_last_day: row.failed,
    oldest_queued_age_seconds: row.oldest === null ? null : (now.getTime() - row.oldest) / 1000,
  };
}

/** The workers an account lent and its unused codes, for its own page. */
export async function lentBy(userId: string, now: Date) {
  const [workers, enrollments] = await Promise.all([
    workerList(now, userId),
    openEnrollments(now, userId),
  ]);
  return { workers, open_enrollments: enrollments };
}

/**
 * What the admin page shows: the queue, the newest release, every worker, the open codes and the
 * latest runs.
 */
export async function adminOverview(now: Date) {
  const [workers, enrollments, queue, newest, recent] = await Promise.all([
    workerList(now),
    openEnrollments(now),
    queueCounts(now),
    newestRelease(),
    db.query.simulation.findMany({
      orderBy: desc(simulation.createdAt),
      limit: RECENT_JOBS,
      with: { jobs: true },
    }),
  ]);
  const names = new Map(workers.map((row) => [row.worker_id, row.name]));
  return {
    queue,
    newest_release: newest,
    workers,
    open_enrollments: enrollments,
    recent_jobs: recent.map((run) => ({
      simulation_id: run.id,
      status: run.status,
      model: run.model,
      step: currentJob(run.jobs)?.step ?? null,
      error: run.error,
      check_of: run.checkOf,
      verdict: run.verdict,
      worker_names: [
        ...new Set(
          run.jobs.flatMap(({ workerId }) =>
            workerId === null ? [] : [names.get(workerId) ?? workerId],
          ),
        ),
      ],
      created_at: run.createdAt.toISOString(),
      started_at: iso(run.startedAt),
      finished_at: iso(run.finishedAt),
    })),
  };
}

/** Run `id` with the history of each of its jobs, the wave first; null when there is no such run. */
export async function runReport(id: string) {
  const [run, events] = await Promise.all([
    db.query.simulation.findFirst({ where: eq(simulation.id, id), with: { jobs: true } }),
    eventsOf(id),
  ]);
  if (run === undefined) return null;
  return {
    run: {
      id: run.id,
      status: run.status,
      model: run.model,
      params: run.params,
      error: run.error,
      created_at: run.createdAt.toISOString(),
      started_at: iso(run.startedAt),
      finished_at: iso(run.finishedAt),
    },
    jobs: run.jobs
      .toSorted((a, b) => Number(a.kind !== "wave") - Number(b.kind !== "wave"))
      .map((row) => ({
        id: row.id,
        kind: row.kind,
        status: row.status,
        input: inputOf(row.kind, run.params),
        events: events.filter((event) => event.job_id === row.id),
      })),
  };
}

export type AdminOverview = Awaited<ReturnType<typeof adminOverview>>;
