import { error } from "@sveltejs/kit";
import { and, desc, eq, gt, isNull, sql } from "drizzle-orm";

import { db } from "#lib/server/db/index.js";
import { enrollment, simulation, user, worker } from "#lib/server/db/schema.js";

/**
 * Machines that run simulations, and the one-use codes that enroll them. Codes and tokens are
 * random secrets shown once; only their SHA-256 digests are stored.
 */

const ENROLLMENT_DAYS = 7;
export const INSTITUTION_MAX = 80;
/**
 * Unused codes plus machines awaiting approval that one account may hold on its own page; admins
 * issue theirs from /admin without a cap.
 */
export const PENDING_MAX = 3;
const DAY_MS = 86_400_000;
const ONLINE_MS = 60_000;
const RECENT_JOBS = 20;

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

/**
 * Who a code's worker belongs to. A code from the admin page enrolls one of our machines: it has
 * no owner, runs without review and may recompute lent machines' runs. A code from the machines
 * page enrolls a machine the account lends, approved at once only for an admin, and `pendingMax`
 * caps the account's unused codes plus machines awaiting approval.
 */
export type Issuer =
  | { userId: null; approved: true }
  | { userId: string; approved: boolean; pendingMax: number };

/** The account's unused, unexpired codes plus its workers still waiting for an admin. */
function pendingCount(userId: string, now: Date) {
  return sql`(select count(*) from ${enrollment} where ${enrollment.createdBy} = ${userId} and ${enrollment.workerId} is null and ${enrollment.expiresAt} > ${now.getTime()})
    + (select count(*) from ${worker} where ${worker.ownerId} = ${userId} and ${worker.approvedAt} is null and ${worker.revokedAt} is null)`;
}

/**
 * Issue a code that enrolls one worker for `institution` within a week. For a lent machine the
 * same statement counts and inserts, so concurrent requests cannot pass the cap; null when the
 * account is at it.
 */
export async function createEnrollment(institution: string, issuer: Issuer, now: Date) {
  const code = newSecret("tse_");
  const expiresAt = new Date(now.getTime() + ENROLLMENT_DAYS * DAY_MS);
  const row = {
    id: crypto.randomUUID(),
    codeHash: await digest(code),
    institution,
    createdAt: now,
    expiresAt,
    workerId: null,
    createdBy: issuer.userId,
    approved: issuer.approved,
  };
  if (issuer.userId === null) {
    await db.insert(enrollment).values(row);
  } else {
    const inserted = await db
      .insert(enrollment)
      .select(
        sql`select ${row.id}, ${row.codeHash}, ${institution}, ${now.getTime()}, ${expiresAt.getTime()}, null, ${issuer.userId}, ${issuer.approved ? 1 : 0}
          where ${pendingCount(issuer.userId, now)} < ${issuer.pendingMax}`,
      )
      .returning({ id: enrollment.id });
    if (inserted.length === 0) return null;
  }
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
    .returning({
      institution: enrollment.institution,
      createdBy: enrollment.createdBy,
      approved: enrollment.approved,
    });
  const spent = spentRows.at(0);
  if (spent === undefined) return null;
  const token = newSecret("tsw_");
  await db.insert(worker).values({
    id: workerId,
    name,
    institution: spent.institution,
    tokenHash: await digest(token),
    createdAt: now,
    ownerId: spent.createdBy,
    approvedAt: spent.approved ? now : null,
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

/** Note a signal from a worker, with the host and image commit a claim reports. */
export async function recordSeen(
  workerId: string,
  { host, revision }: { host?: string | null; revision?: string | null },
  now: Date,
): Promise<void> {
  await db
    .update(worker)
    .set({ lastSeenAt: now, lastHost: host ?? undefined, revision })
    .where(eq(worker.id, workerId));
}

/**
 * Revoke a worker's token; with `ownerId`, only a worker that account lent. False when no such
 * worker exists.
 */
export async function revoke(workerId: string, now: Date, ownerId?: string): Promise<boolean> {
  const rows = await db
    .update(worker)
    .set({ revokedAt: sql`coalesce(${worker.revokedAt}, ${now.getTime()})` })
    .where(
      and(eq(worker.id, workerId), ownerId === undefined ? undefined : eq(worker.ownerId, ownerId)),
    )
    .returning({ id: worker.id });
  return rows.length > 0;
}

/** Let an unrevoked worker claim runs. False when no such worker exists or it was revoked. */
export async function approve(workerId: string, now: Date): Promise<boolean> {
  const rows = await db
    .update(worker)
    .set({ approvedAt: sql`coalesce(${worker.approvedAt}, ${now.getTime()})` })
    .where(and(eq(worker.id, workerId), isNull(worker.revokedAt)))
    .returning({ id: worker.id });
  return rows.length > 0;
}

const iso = (date: Date | null) => date?.toISOString() ?? null;

const lastSeen = (row: Worker) => row.lastSeenAt?.getTime() ?? 0;

/**
 * The enrolled workers, every one or those `ownerId` lent, with the runs each holds: active ones
 * by last signal, revoked ones last.
 */
async function workerList(now: Date, ownerId?: string) {
  const [rows, running] = await Promise.all([
    db
      .select({ worker, ownerEmail: user.email })
      .from(worker)
      .leftJoin(user, eq(worker.ownerId, user.id))
      .where(ownerId === undefined ? undefined : eq(worker.ownerId, ownerId)),
    db.select().from(simulation).where(eq(simulation.status, "running")),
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
      .filter((run) => run.workerId === row.id)
      .map((run) => ({
        simulation_id: run.id,
        model: run.model,
        step: run.step,
        started_at: iso(run.startedAt),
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

/** The workers an account lent and its unused codes, for its own page. */
export async function lentBy(userId: string, now: Date) {
  const [workers, enrollments] = await Promise.all([
    workerList(now, userId),
    openEnrollments(now, userId),
  ]);
  return { workers, open_enrollments: enrollments };
}

/** What the admin page shows: the queue, every worker, the open codes and the latest runs. */
export async function adminOverview(now: Date) {
  const [workers, enrollments, queue, recent] = await Promise.all([
    workerList(now),
    openEnrollments(now),
    queueCounts(now),
    db.select().from(simulation).orderBy(desc(simulation.createdAt)).limit(RECENT_JOBS),
  ]);
  const names = new Map(workers.map((row) => [row.worker_id, row.name]));
  return {
    queue,
    workers,
    open_enrollments: enrollments,
    recent_jobs: recent.map((run) => ({
      simulation_id: run.id,
      status: run.status,
      model: run.model,
      step: run.step,
      error: run.error,
      check_of: run.checkOf,
      verdict: run.verdict,
      worker_id: run.workerId,
      worker_name: run.workerId === null ? null : (names.get(run.workerId) ?? null),
      created_at: run.createdAt.toISOString(),
      started_at: iso(run.startedAt),
      finished_at: iso(run.finishedAt),
    })),
  };
}
