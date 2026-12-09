import { eq } from "drizzle-orm";

import { db } from "#lib/server/db/index.js";
import { user } from "#lib/server/db/auth.schema.js";

/** The recovery mail. The link is Better Auth's, which checks the token and then opens /reset-password. */
export function resetMail(url: string): { subject: string; text: string } {
  return {
    subject: "Restablecer su contraseña de Tsunami",
    text: [
      "Recibimos un pedido para restablecer la contraseña de su cuenta de Tsunami.",
      "",
      "Para elegir una nueva, abra este enlace. Vence en una hora:",
      url,
      "",
      "Si no lo pidió, ignore este correo. Su contraseña no cambia.",
    ].join("\n"),
  };
}

/**
 * Opening the reset link proves the user owns the email. Marking it verified
 * keeps the new password when a provider sign-in later joins this user
 * (see provider-claim.ts).
 */
export async function markEmailProven(userId: string): Promise<void> {
  await db.update(user).set({ emailVerified: true }).where(eq(user.id, userId));
}
