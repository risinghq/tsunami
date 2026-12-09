import { fail, isHttpError, isRedirect } from "@sveltejs/kit";
import { APIError } from "better-auth/api";
import { beforeEach, describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({
  mailConfigured: true,
  signInEmail: vi.fn(),
  signUpEmail: vi.fn(),
  requestPasswordReset: vi.fn(),
  resetPassword: vi.fn(),
}));

vi.mock("#lib/server/auth.js", () => ({
  socialProviders: [],
  auth: {
    api: {
      signInEmail: mocks.signInEmail,
      signUpEmail: mocks.signUpEmail,
      requestPasswordReset: mocks.requestPasswordReset,
      resetPassword: mocks.resetPassword,
    },
  },
}));
vi.mock("#lib/server/mailer.js", () => ({
  get mailConfigured() {
    return mocks.mailConfigured;
  },
}));

import {
  actions as forgotActions,
  load as forgotLoad,
} from "../../routes/forgot-password/+page.server";
import { actions as loginActions } from "../../routes/login/+page.server";
import {
  actions as resetActions,
  load as resetLoad,
} from "../../routes/reset-password/+page.server";
import { actions as signupActions } from "../../routes/signup/+page.server";

function post(path: string, fields: Record<string, string>) {
  const url = new URL(path, "https://web.example");
  const body = new FormData();
  for (const [name, value] of Object.entries(fields)) body.set(name, value);
  return { url, request: new Request(url, { method: "POST", body }) } as never;
}

function refused(code: string) {
  return new APIError("BAD_REQUEST", { code, message: code });
}

async function thrown(run: () => unknown): Promise<unknown> {
  try {
    await run();
  } catch (caught) {
    return caught;
  }
  throw new Error("expected a throw");
}

beforeEach(() => {
  vi.resetAllMocks();
  mocks.mailConfigured = true;
});

describe("sign in", () => {
  it("puts wrong credentials on the email field without naming which one is wrong", async () => {
    mocks.signInEmail.mockRejectedValue(refused("INVALID_EMAIL_OR_PASSWORD"));
    expect(
      await loginActions.default(post("/login", { email: " a@b.pe ", password: "x" })),
    ).toEqual(
      fail(400, {
        email: "a@b.pe",
        problems: { email: "El correo o la contraseña no son correctos" },
      }),
    );
  });
});

describe("sign up", () => {
  const fields = { name: "Ana", email: "a@b.pe", password: "longenough" };

  it.each([
    [
      "USER_ALREADY_EXISTS_USE_ANOTHER_EMAIL",
      { email: "Ya existe una cuenta con este correo" },
      true,
    ],
    ["PASSWORD_TOO_SHORT", { password: "Elija una contraseña de 8 a 128 caracteres" }, false],
    ["FAILED_TO_CREATE_USER", { email: "No se pudo crear la cuenta con este correo" }, false],
  ])("turns %s into a problem on its field", async (code, problems, existing) => {
    mocks.signUpEmail.mockRejectedValue(refused(code));
    expect(await signupActions.default(post("/signup", fields))).toEqual(
      fail(400, { name: "Ana", email: "a@b.pe", problems, existing }),
    );
  });

  it("refuses a short password before creating the account", async () => {
    expect(await signupActions.default(post("/signup", { ...fields, password: "short" }))).toEqual(
      fail(400, {
        name: "Ana",
        email: "a@b.pe",
        problems: { password: "La contraseña necesita al menos 8 caracteres" },
        existing: false,
      }),
    );
    expect(mocks.signUpEmail).not.toHaveBeenCalled();
  });
});

describe("forgot password", () => {
  it("does not exist while the deployment cannot send mail", async () => {
    mocks.mailConfigured = false;
    const fromLoad = await thrown(() => forgotLoad({} as never));
    const fromAction = await thrown(() =>
      forgotActions.default(post("/forgot-password", { email: "a@b.pe" })),
    );
    expect(isHttpError(fromLoad) && fromLoad.status).toBe(404);
    expect(isHttpError(fromAction) && fromAction.status).toBe(404);
  });

  it("asks for a complete email", async () => {
    expect(await forgotActions.default(post("/forgot-password", { email: "ana" }))).toEqual(
      fail(400, {
        email: "ana",
        problems: { email: "Escriba el correo completo, como nombre@ejemplo.com" },
        sent: null,
      }),
    );
  });

  it("gives the same answer for an unknown address and past the hourly limit", async () => {
    mocks.requestPasswordReset.mockRejectedValueOnce(refused("USER_NOT_FOUND"));
    const errorLog = vi.spyOn(console, "error").mockImplementation(() => undefined);
    const ask = () => forgotActions.default(post("/forgot-password", { email: "limit@b.pe" }));

    const answers = await Promise.all([ask(), ask(), ask(), ask()]);

    expect(answers).toEqual(
      Array.from({ length: 4 }, () => ({ email: "limit@b.pe", problems: {}, sent: "limit@b.pe" })),
    );
    expect(mocks.requestPasswordReset).toHaveBeenCalledTimes(3);
    expect(mocks.requestPasswordReset).toHaveBeenCalledWith({
      body: { email: "limit@b.pe", redirectTo: "/reset-password" },
    });
    errorLog.mockRestore();
  });
});

describe("reset password", () => {
  it("shows the expired page when Better Auth rejected the link", () => {
    const url = new URL("https://web.example/reset-password?error=INVALID_TOKEN&token=t");
    expect(resetLoad({ url } as never)).toEqual({ token: null });
  });

  it("saves the new password with the link's token and sends the user to sign in", async () => {
    mocks.resetPassword.mockResolvedValue({});
    const caught = await thrown(() =>
      resetActions.default(post("/reset-password?token=tok", { password: "brandnewpass" })),
    );
    expect(isRedirect(caught) && caught.location).toBe("/login?reset=1");
    expect(mocks.resetPassword).toHaveBeenCalledWith({
      body: { newPassword: "brandnewpass", token: "tok" },
    });
  });

  it("marks a used or old link as expired", async () => {
    mocks.resetPassword.mockRejectedValue(refused("INVALID_TOKEN"));
    expect(
      await resetActions.default(post("/reset-password?token=old", { password: "brandnewpass" })),
    ).toEqual(fail(400, { problems: {}, expired: true }));
  });

  it("refuses a short password before spending the token", async () => {
    expect(
      await resetActions.default(post("/reset-password?token=tok", { password: "short" })),
    ).toEqual(
      fail(400, {
        problems: { password: "La contraseña necesita al menos 8 caracteres" },
        expired: false,
      }),
    );
    expect(mocks.resetPassword).not.toHaveBeenCalled();
  });
});
