import type { MailContent } from "@tsdhn/mail";
import { env, waitUntil } from "cloudflare:workers";

/** The Worker's mail binding accepts only this address. */
const FROM = { email: "no-reply@rising.sh", name: "Tsunami" };

/**
 * Sends in the background and logs a failure. A caller that awaited the send
 * would answer later for an existing account than for an unknown one, which
 * tells a stranger which emails have accounts.
 */
export function sendMail(to: string, mail: MailContent): void {
  waitUntil(
    env.EMAIL.send({ from: FROM, to, ...mail }).catch((error: unknown) => {
      console.error("mail: send failed", error);
    }),
  );
}
