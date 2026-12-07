import { isHttpError, isRedirect } from "@sveltejs/kit";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { POST } from "./+server";

const signInSocial = vi.hoisted(() =>
  vi.fn<(input: { body: Record<string, unknown> }) => Promise<{ url?: string }>>(),
);

vi.mock("#lib/server/auth.js", () => ({
  auth: { api: { signInSocial } },
  socialProviders: ["github"],
}));

function post(provider: string, redirectTo?: string) {
  const url = new URL(`https://web.example/login/${provider}`);
  if (redirectTo !== undefined) url.searchParams.set("redirectTo", redirectTo);
  const event = { params: { provider }, request: new Request(url, { method: "POST" }), url };
  return Promise.resolve()
    .then(() => POST(event as never))
    .then(
      () => {
        throw new Error("expected the route to end in a redirect or an error");
      },
      (caught: unknown) => caught,
    );
}

describe("starting a provider sign-in", () => {
  beforeEach(() => {
    signInSocial.mockReset();
  });

  it("sends the browser to the provider and brings it back to the asked page", async () => {
    signInSocial.mockResolvedValue({ url: "https://github.com/login/oauth/authorize?x=1" });

    const outcome = await post("github", "/simulations/abc");

    expect(isRedirect(outcome) && outcome.location).toBe(
      "https://github.com/login/oauth/authorize?x=1",
    );
    expect(signInSocial.mock.lastCall?.[0].body).toMatchObject({
      provider: "github",
      callbackURL: "/simulations/abc",
      errorCallbackURL: "/login?redirectTo=%2Fsimulations%2Fabc",
    });
  });

  it("answers 404 for a provider this deployment does not offer", async () => {
    const outcome = await post("google");

    expect(isHttpError(outcome) && outcome.status).toBe(404);
    expect(signInSocial).not.toHaveBeenCalled();
  });

  it("refuses to send the browser anywhere but a provider", async () => {
    signInSocial.mockResolvedValue({ url: "https://evil.example/authorize" });

    expect(isRedirect(await post("github"))).toBe(false);
  });

  it("answers 502 when the provider gives no authorization URL", async () => {
    signInSocial.mockResolvedValue({});

    const outcome = await post("github");

    expect(isHttpError(outcome) && outcome.status).toBe(502);
  });
});
