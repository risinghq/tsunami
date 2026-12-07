import { describe, expect, it, vi } from "vitest";

import { isAdmin } from "./admin.js";

vi.mock("$app/env/private", () => ({ ADMIN_EMAILS: "ops@example.com" }));

const verified = (email: string) => ({ email, emailVerified: true });

describe("isAdmin", () => {
  it("admits a verified email on the list, in any case and spacing", () => {
    expect(isAdmin(verified("Ana@Example.com"), " ops@example.com , ana@example.com")).toBe(true);
  });

  it("refuses an unverified email on the list, since a password account can claim any address", () => {
    expect(isAdmin({ email: "ana@example.com", emailVerified: false }, "ana@example.com")).toBe(
      false,
    );
  });

  it("refuses everyone when the list is empty, and a signed-out visitor", () => {
    expect(isAdmin(verified("ana@example.com"), "")).toBe(false);
    expect(isAdmin(verified(""), " , ")).toBe(false);
    expect(isAdmin(undefined, "ana@example.com")).toBe(false);
  });

  it("reads ADMIN_EMAILS by default", () => {
    expect(isAdmin(verified("ops@example.com"))).toBe(true);
    expect(isAdmin(verified("ana@example.com"))).toBe(false);
  });
});
