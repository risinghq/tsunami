import { renderResetMail } from "@tsdhn/mail";
import { describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({ where: vi.fn(), set: vi.fn() }));
vi.mock("#lib/server/db/index.js", () => ({
  db: {
    update: () => ({
      set: (values: unknown) => {
        mocks.set(values);
        return { where: mocks.where };
      },
    }),
  },
}));

const { markEmailProven } = await import("./password-reset");

// Better Auth's link carries the return page as a second query parameter.
const LINK = "https://tsunami.example/api/auth/reset-password/tok?callbackURL=/reset-password&x=1";

describe("password reset", () => {
  it("renders the mail with the link in both parts", async () => {
    const mail = await renderResetMail(LINK);
    expect(mail.subject).toBe("Restablecer su contraseña de Tsunami");
    expect(mail.text).toContain(LINK);
    expect(mail.html).toContain(`href="${LINK.replace("&", "&amp;")}"`);
    expect(mail.html).not.toContain("&x=1");
  });

  it("marks the user's email verified", async () => {
    await markEmailProven("user-1");
    expect(mocks.set).toHaveBeenCalledWith({ emailVerified: true });
    expect(mocks.where).toHaveBeenCalledOnce();
  });
});
