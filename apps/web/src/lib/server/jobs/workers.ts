import { error } from "@sveltejs/kit";
import { and, desc, eq, gt, inArray, isNull, sql } from "drizzle-orm";

import { db } from "#lib/server/db/index.js";
import { enrollment, simulation, worker } from "#lib/server/db/schema.js";

/**
 * Machines that run simulations, and the one-use codes that enroll them. Codes and tokens are
 * random secrets shown once; only their SHA-256 digests are stored.
 */

export const ENROLLMENT_DAYS = 7;
export const INSTITUTION_MAX = 80;
const DAY_MS = 86_400_000;
const ONLINE_MS = 60_000;
const RECENT_JOBS = 50;

export type Worker = typeof worker.$inferSelect;

const encoder = new TextEncoder();

async function digest(secret: string): Promise<string> {
  const bytes = new Uint8Array(await crypto.subtle.digest("SHA-256", encoder.encode(secret)));
  return Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join("");
}

function newSecret(prefix: string): string {
  const bytes = crypto.getRandomValues(new Uint8Array(32));
  return (
    prefix +
    btoa(String.fromCharCode(...bytes))
      .replace(/\+/gu, "-")
      .replace(/\//gu, "_")
      .replace(/=+$/u, "")
  );
}

/** Issue a code that enrolls one worker for `institution` within a week. */
export async function createEnrollment(institution: string, now: Date) {
  const code = newSecret("tse_");
  const expiresAt = new Date(now.getTime() + ENROLLMENT_DAYS * DAY_MS);
  await db.insert(enrollment).values({
    id: crypto.randomUUID(),
    codeHash: await digest(code),
    institution,
    createdAt: now,
    expiresAt,
  });
  return { code, institution, expires_at: expiresAt.toISOString() };
}

/**
 * Trade a code for a worker token. The code is spent by the same statement that checks it, so two
 * workers racing on one code get one token. Returns null for an unknown, used or expired code.
 */
export async function enroll(code: string, name: string, now: Date) {
  const workerId = crypto.randomUUID();
  const spentRows = await db
    .update(enrollment)
    .set({ workerId })
    .where(
      and(
        eq(enrollment.codeHash, await digest(code)),
        isNull(enrollment.workerId),
        gt(enrollment.expiresAt, now),
      ),
    )
    .returning({ institution: enrollment.institution });
  const spent = spentRows.at(0);
  if (spent === undefined) return null;
  const token = newSecret("tsw_");
  await db.insert(worker).values({
    id: workerId,
    name,
    institution: spent.institution,
    tokenHash: await digest(token),
    createdAt: now,
  });
  return { worker_id: workerId, name, institution: spent.institution, token };
}

/** The unrevoked worker that sent `request`'s bearer token, or a 401. */
export async function requireWorker(request: Request): Promise<Worker> {
  const header = request.headers.get("authorization") ?? "";
  const token = header.startsWith("Bearer ") ? header.slice(7) : "";
  const found = token
    ? await db.query.worker.findFirst({
        where: and(eq(worker.tokenHash, await digest(token)), isNull(worker.revokedAt)),
      })
    : undefined;
  if (!found) error(401, "Invalid, missing or revoked worker token");
  return found;
}

export async function recordSeen(workerId: string, host: string | null, now: Date): Promise<void> {
  await db
    .update(worker)
    .set({ lastSeenAt: now, ...(host !== null && host !== "" ? { lastHost: host } : {}) })
    .where(eq(worker.id, workerId));
}

/** Revoke a worker's token. False when no such worker exists. */
export async function revoke(workerId: string, now: Date): Promise<boolean> {
  const rows = await db
    .update(worker)
    .set({ revokedAt: sql`coalesce(${worker.revokedAt}, ${now.getTime()})` })
    .where(eq(worker.id, workerId))
    .returning({ id: worker.id });
  return rows.length > 0;
}

const iso = (date: Date | null) => date?.toISOString() ?? null;

/** Every enrolled worker, revoked ones included, and the codes still waiting for one. */
export async function remoteWorkers(now: Date) {
  const [workers, open] = await Promise.all([
    db.select().from(worker).orderBy(desc(worker.createdAt)),
    db
      .select()
      .from(enrollment)
      .where(and(isNull(enrollment.workerId), gt(enrollment.expiresAt, now)))
      .orderBy(desc(enrollment.createdAt)),
  ]);
  return {
    workers: workers.map((row) => ({
      worker_id: row.id,
      name: row.name,
      institution: row.institution,
      created_at: row.createdAt.toISOString(),
      last_seen_at: iso(row.lastSeenAt),
      revoked_at: iso(row.revokedAt),
    })),
    open_enrollments: open.map((row) => ({
      id: row.id,
      institution: row.institution,
      created_at: row.createdAt.toISOString(),
      expires_at: row.expiresAt.toISOString(),
    })),
  };
}

async function queueCounts(now: Date) {
  const dayAgo = now.getTime() - DAY_MS;
  const [row] = await db
    .select({
      queued: sql<number>`count(*) filter (where ${simulation.status} = 'queued' and ${simulation.availableAt} is not null)`,
      running: sql<number>`count(*) filter (where ${simulation.status} = 'running')`,
      completed: sql<number>`count(*) filter (where ${simulation.status} = 'completed' and ${simulation.finishedAt} > ${dayAgo})`,
      failed: sql<number>`count(*) filter (where ${simulation.status} = 'failed' and ${simulation.finishedAt} > ${dayAgo})`,
      oldest: sql<
        number | null
      >`min(case when ${simulation.status} = 'queued' and ${simulation.availableAt} is not null then ${simulation.createdAt} end)`,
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

async function activeWorkers(now: Date) {
  const seen = await db
    .select({ id: worker.id, lastSeenAt: worker.lastSeenAt })
    .from(worker)
    .where(gt(worker.lastSeenAt, new Date(now.getTime() - DAY_MS)))
    .orderBy(desc(worker.lastSeenAt));
  const held = seen.length
    ? await db
        .select()
        .from(simulation)
        .where(
          and(
            eq(simulation.status, "running"),
            inArray(
              simulation.workerId,
              seen.map((w) => w.id),
            ),
          ),
        )
    : [];
  return seen.map((w) => ({
    worker_id: w.id,
    last_seen_at: iso(w.lastSeenAt),
    online: (w.lastSeenAt?.getTime() ?? 0) > now.getTime() - ONLINE_MS,
    jobs: held
      .filter((run) => run.workerId === w.id)
      .map((run) => ({
        simulation_id: run.id,
        model: run.model,
        step: run.step,
        started_at: iso(run.startedAt),
      })),
  }));
}

/** What the admin page shows: who is working, the queue, and the latest runs. */
export async function adminOverview(now: Date) {
  const [workers, queue, recent] = await Promise.all([
    activeWorkers(now),
    queueCounts(now),
    db.select().from(simulation).orderBy(desc(simulation.createdAt)).limit(RECENT_JOBS),
  ]);
  return {
    workers,
    queue,
    recent_jobs: recent.map((run) => ({
      simulation_id: run.id,
      status: run.status,
      model: run.model,
      step: run.step,
      error: run.error,
      worker_id: run.workerId,
      created_at: run.createdAt.toISOString(),
      started_at: iso(run.startedAt),
      finished_at: iso(run.finishedAt),
    })),
  };
}
