import { isRedirect } from "@sveltejs/kit";
import { describe, expect, it, vi } from "vitest";

import { signInErrorMessage } from "#lib/sign-in-error.js";

import { actions as loginActions, load as loginLoad } from "./login/+page.server";
import { actions as signupActions, load as signupLoad } from "./signup/+page.server";

// The real auth module reads private environment variables and a database.
vi.mock("#lib/server/auth.js", () => ({
  auth: { api: { signInEmail: vi.fn(), signUpEmail: vi.fn() } },
  socialProviders: ["google", "github"],
}));
vi.mock("#lib/server/mailer.js", () => ({ mailConfigured: false }));

function landing(run: () => unknown): Promise<string> {
  return Promise.resolve()
    .then(run)
    .then(
      () => {
        throw new Error("expected a redirect");
      },
      (caught) => {
        if (!isRedirect(caught)) throw caught;
        return caught.location;
      },
    );
}

function url(redirectTo: string) {
  const target = new URL("https://web.example/login");
  target.searchParams.set("redirectTo", redirectTo);
  return target;
}

function submit(redirectTo: string) {
  const body = new URLSearchParams({ name: "Ana", email: "ana@example.com", password: "12345678" });
  return {
    request: new Request("https://web.example/login", { method: "POST", body }),
    url: url(redirectTo),
  };
}

const HOSTILE = ["/\t/evil.example", "/\n/evil.example", "//evil.example", "/\\evil.example"];

describe("where sign-in and sign-up send a user afterwards", () => {
  it("returns a signed-in visitor to the page they asked for", async () => {
    const context = { locals: { user: { id: "u" } }, url: url("/simulations/abc?x=1") };

    expect(await landing(() => loginLoad(context as never))).toBe("/simulations/abc?x=1");
    expect(await landing(() => signupLoad(context as never))).toBe("/simulations/abc?x=1");
  });

  it.each(HOSTILE)("keeps %j on this site", async (hostile) => {
    const context = { locals: { user: { id: "u" } }, url: url(hostile) };

    expect(await landing(() => loginLoad(context as never))).toBe("/simulations");
    expect(await landing(() => signupLoad(context as never))).toBe("/simulations");
    expect(await landing(() => loginActions.default(submit(hostile) as never))).toBe(
      "/simulations",
    );
    expect(await landing(() => signupActions.default(submit(hostile) as never))).toBe("/new");
  });

  it("takes a new account to its first simulation and a returning user to their list", async () => {
    const plain = (path: string) => ({
      request: submit("/").request,
      url: new URL(`https://web.example${path}`),
    });

    expect(await landing(() => signupActions.default(plain("/signup") as never))).toBe("/new");
    expect(await landing(() => loginActions.default(plain("/login") as never))).toBe(
      "/simulations",
    );
  });
});

describe("what a signed-out visitor sees on the sign-in pages", () => {
  const signedOut = (path: string) => ({ locals: {}, url: new URL(`https://web.example${path}`) });

  it("offers the configured providers and explains a failed provider sign-in", () => {
    expect(loginLoad(signedOut("/login?error=account_not_linked") as never)).toEqual({
      providers: ["google", "github"],
      providerError: signInErrorMessage("account_not_linked"),
      recovery: false,
      passwordChanged: false,
    });
    expect(signupLoad(signedOut("/signup") as never)).toEqual({ providers: ["google", "github"] });
  });
});
