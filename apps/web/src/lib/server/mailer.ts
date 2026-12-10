import type { MailContent } from "@tsdhn/mail";
import { MAIL_FROM, SMTP_URL } from "$app/env/private";
import { createTransport } from "nodemailer";

function isSet(value: string | undefined): value is string {
  return value !== undefined && value !== "";
}

/** Password recovery is offered only when the deployment can send mail. */
export const mailConfigured = isSet(SMTP_URL) && isSet(MAIL_FROM);

const transport = mailConfigured ? createTransport(SMTP_URL) : null;

/**
 * Renders and sends in the background and logs a failure. A caller that
 * awaited the send would answer later for an existing account than for an
 * unknown one, which tells a stranger which emails have accounts.
 */
export function sendMail(to: string, content: Promise<MailContent>): void {
  if (transport === null) {
    console.error("mail: SMTP_URL or MAIL_FROM is not set; nothing sent");
    return;
  }
  content
    .then((mail) => transport.sendMail({ from: MAIL_FROM, to, ...mail }))
    .catch((error: unknown) => {
      console.error("mail: send failed", error);
    });
}
