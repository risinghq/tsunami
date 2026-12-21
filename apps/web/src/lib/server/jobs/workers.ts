import { error } from "@sveltejs/kit";
import { and, eq, gt, isNull, sql } from "drizzle-orm";

import { db } from "#lib/server/db/index.js";
import { enrollment, worker } from "#lib/server/db/schema.js";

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
 * A code's worker is ours (no owner, approved, rechecks lent machines) or lent by `userId`, whose
 * unused codes plus machines awaiting approval stay under `pendingMax`.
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
