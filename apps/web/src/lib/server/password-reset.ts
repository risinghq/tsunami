import { eq } from "drizzle-orm";

import { db } from "#lib/server/db/index.js";
import { user } from "#lib/server/db/auth.schema.js";

/**
 * Opening the reset link proves the user owns the email. Marking it verified
 * keeps the new password when a provider sign-in later joins this user
 * (see provider-claim.ts).
 */
export async function markEmailProven(userId: string): Promise<void> {
  await db.update(user).set({ emailVerified: true }).where(eq(user.id, userId));
}
