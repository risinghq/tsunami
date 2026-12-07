import type { RequestEvent } from "@sveltejs/kit";
import { describe, expect, it, vi } from "vitest";

import type { auth as Auth } from "#lib/server/auth.js";
import type { SimulationDatabase } from "#lib/server/simulation-repository.js";

import { DEMO_USER } from "./canned.js";
import { createPreviewHandle } from "./hook.js";

function fakeAuth(session: unknown) {
  const getSession = vi.fn(() => Promise.resolve(session));
  const signInEmail = vi.fn(() => Promise.resolve({}));
  const auth = { api: { getSession, signInEmail } } as unknown as typeof Auth;
  return { auth, getSession, signInEmail };
}

async function visit(path: string, auth: typeof Auth) {
  const handle = createPreviewHandle({
    auth,
    // These paths never reach the compute stub, so it needs no database.
    db: null as unknown as SimulationDatabase,
    computeApiToken: "token",
  });
  const event = {
    url: new URL(`http://preview.test${path}`),
    request: new Request(`http://preview.test${path}`),
    cookies: { getAll: () => [{ name: "session", value: "a b" }] },
  } as unknown as RequestEvent;
  const resolve = vi.fn(() => Promise.resolve(new Response("page")));
  await handle({ event, resolve });
  return { event, resolve };
}

describe("preview handle", () => {
  it("serves the quake pages signed out, as a reader sees them", async () => {
    const { auth, getSession, signInEmail } = fakeAuth(null);
    const { resolve } = await visit("/quakes/405", auth);

    expect(resolve).toHaveBeenCalledOnce();
    expect(getSession).not.toHaveBeenCalled();
    expect(signInEmail).not.toHaveBeenCalled();
  });

  it("serves the forecast pages signed out, as a reader sees them", async () => {
    const { auth, getSession, signInEmail } = fakeAuth(null);
    const { resolve } = await visit("/forecasts/pv0000pr01", auth);

    expect(resolve).toHaveBeenCalledOnce();
    expect(getSession).not.toHaveBeenCalled();
    expect(signInEmail).not.toHaveBeenCalled();
  });

  it("serves the landing page signed out, as a visitor sees it", async () => {
    const { auth, signInEmail } = fakeAuth(null);
    const { resolve } = await visit("/", auth);

    expect(signInEmail).not.toHaveBeenCalled();
    expect(resolve).toHaveBeenCalledOnce();
  });

  it("signs in the demo user before a member page", async () => {
    const { auth, signInEmail } = fakeAuth(null);
    const { event, resolve } = await visit("/simulations", auth);

    expect(signInEmail).toHaveBeenCalledWith(
      expect.objectContaining({
        body: { email: DEMO_USER.email, password: DEMO_USER.password },
      }),
    );
    expect(event.request.headers.get("cookie")).toBe("session=a%20b");
    expect(resolve).toHaveBeenCalledOnce();
  });

  it("keeps an existing session", async () => {
    const { auth, signInEmail } = fakeAuth({ user: { id: "u" } });
    const { resolve } = await visit("/simulations", auth);

    expect(signInEmail).not.toHaveBeenCalled();
    expect(resolve).toHaveBeenCalledOnce();
  });
});
