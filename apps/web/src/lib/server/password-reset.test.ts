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

const { markEmailProven, resetMail } = await import("./password-reset");

describe("password reset", () => {
  it("puts the link in the mail", () => {
    const mail = resetMail("https://tsunami.example/api/auth/reset-password/tok");
    expect(mail.text).toContain("https://tsunami.example/api/auth/reset-password/tok");
  });

  it("marks the user's email verified", async () => {
    await markEmailProven("user-1");
    expect(mocks.set).toHaveBeenCalledWith({ emailVerified: true });
    expect(mocks.where).toHaveBeenCalledOnce();
  });
});
