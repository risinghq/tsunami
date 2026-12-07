import { describe, expect, it } from "vitest";

import { signInErrorMessage } from "./sign-in-error.js";

describe("signInErrorMessage", () => {
  it("is null without an error", () => {
    expect(signInErrorMessage(null)).toBeNull();
    expect(signInErrorMessage("")).toBeNull();
  });

  it("sends a password user back to the password form", () => {
    expect(signInErrorMessage("account_not_linked")).toContain("contraseña");
  });

  it("gives a generic message for an unknown code", () => {
    expect(signInErrorMessage("invalid_code")).toBe(
      "No se pudo iniciar sesión con esa cuenta. Intente de nuevo.",
    );
  });
});
