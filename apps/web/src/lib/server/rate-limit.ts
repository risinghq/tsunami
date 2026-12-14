import { env } from "cloudflare:workers";
import { lte, sql } from "drizzle-orm";

import { resetMail } from "#lib/server/db/schema.js";
import type { SimulationDatabase } from "#lib/server/simulation-repository.js";

/**
 * Visitors may ask for estimates without an account. The limit is in
 * cloudflare.config.ts: each edit of the form asks once after a 400 ms pause,
 * so 60 a minute covers steady typing.
 */
export async function allowVisitorEstimate(address: string): Promise<boolean> {
  const { success } = await env.ESTIMATE_LIMIT.limit({ key: address });
  return success;
}

const RESET_MAILS = 3;
const RESET_WINDOW_MS = 3_600_000;

/**
 * Counts one recovery mail for the address and says whether it stays within
 * three an hour, so the form cannot flood someone's inbox. Cloudflare's rate
 * limits last a minute at most, so the count is in the database.
 */
export async function allowResetMail(
  database: Pick<SimulationDatabase, "batch" | "delete" | "insert">,
  email: string,
  now = new Date(),
): Promise<boolean> {
  const [, counted] = await database.batch([
    database
      .delete(resetMail)
      .where(lte(resetMail.startedAt, new Date(now.getTime() - RESET_WINDOW_MS))),
    database
      .insert(resetMail)
      .values({ email, startedAt: now, count: 1 })
      .onConflictDoUpdate({ target: resetMail.email, set: { count: sql`${resetMail.count} + 1` } })
      .returning({ count: resetMail.count }),
  ]);
  return (counted[0]?.count ?? 0) <= RESET_MAILS;
}
