import { type MailContent, renderResetMail } from "@tsdhn/mail";
import { eq } from "drizzle-orm";
import { afterAll, describe, expect, it, vi } from "vitest";

import { openTestDatabase } from "../../../test/d1.ts";
import { user } from "./db/schema";

const mocks = vi.hoisted(() => ({ sendMail: vi.fn<(to: string, mail: MailContent) => void>() }));
const database = await openTestDatabase();

vi.mock("$app/env/private", () => ({
  BETTER_AUTH_SECRET: "a-test-secret-that-is-long-enough-for-better-auth",
  ORIGIN: "https://tsunami.example",
  ADMIN_EMAILS: undefined,
  GOOGLE_CLIENT_ID: undefined,
  GOOGLE_CLIENT_SECRET: undefined,
  GITHUB_CLIENT_ID: undefined,
  GITHUB_CLIENT_SECRET: undefined,
  TSDHN_PREVIEW: undefined,
}));
vi.mock("$app/server", () => ({ getRequestEvent: () => undefined }));
vi.mock("#lib/server/db/index.js", () => ({ db: database.db }));
vi.mock("#lib/server/mailer.js", () => ({ sendMail: mocks.sendMail }));

const { auth } = await import("./auth");

const ANA = { name: "Ana", email: "ana@dhn.pe", password: "first-password" };
// Better Auth's link carries the return page as a second query parameter.
const LINK = "https://tsunami.example/api/auth/reset-password/tok?callbackURL=/reset-password&x=1";

afterAll(() => database.close());

describe("password reset", () => {
  it("renders the mail with the link in both parts", () => {
    const mail = renderResetMail(LINK);
    expect(mail.subject).toBe("Restablecer su contraseña de Tsunami");
    expect(mail.text).toContain(LINK);
    expect(mail.html).toContain(`href="${LINK.replace("&", "&amp;")}"`);
    expect(mail.html).not.toContain("&x=1");
  });

  it("changes the password through the mailed link, and proves the email", async () => {
    await auth.api.signUpEmail({ body: ANA });
    await auth.api.requestPasswordReset({
      body: { email: ANA.email, redirectTo: "/reset-password" },
    });
    const [to, mail] = mocks.sendMail.mock.calls[0];
    expect(to).toBe(ANA.email);
    const token = /\/reset-password\/([^?\s]+)/u.exec(mail.text)?.[1];

    await auth.api.resetPassword({ body: { token, newPassword: "second-password" } });

    const signIn = (password: string) =>
      auth.api.signInEmail({ body: { email: ANA.email, password } });
    await expect(signIn(ANA.password)).rejects.toMatchObject({
      body: { code: "INVALID_EMAIL_OR_PASSWORD" },
    });
    await expect(signIn("second-password")).resolves.toMatchObject({ user: { email: ANA.email } });
    const [row] = await database.db.select().from(user).where(eq(user.email, ANA.email));
    expect(row.emailVerified).toBe(true);
  });
});
