import type { Handle } from "@sveltejs/kit/hooks";

import type { auth as Auth } from "#lib/server/auth.js";

import { DEMO_USER } from "./canned.js";

/** These pages remain signed out. All other pages sign in the demo user first. The landing page is
 * here because a signed-in user is redirected past it. */
const SIGNED_OUT_PAGES = new Set(["/", "/login", "/signup", "/forgot-password", "/reset-password"]);
/** Public pages keep whatever session the visitor has, so a reviewer sees them as a reader does. */
const PUBLIC_PREFIXES = ["/events", "/files", "/docs", "/gallery"];

interface Options {
  auth: typeof Auth;
  /** Fills the database and bucket with rows and files dated relative to `now`. */
  prepare: (now: number) => Promise<void>;
}

/** Seed the preview's data once, then sign in the demo user for member pages. */
export function createPreviewHandle({ auth, prepare }: Options): Handle {
  let prepared: Promise<void> | undefined;

  return async ({ event, resolve }) => {
    const { pathname } = event.url;
    await (prepared ??= prepare(Date.now()));
    if (
      SIGNED_OUT_PAGES.has(pathname) ||
      PUBLIC_PREFIXES.some((prefix) => pathname.startsWith(prefix)) ||
      pathname.startsWith("/api/auth")
    ) {
      return resolve(event);
    }
    if (await auth.api.getSession({ headers: event.request.headers })) return resolve(event);

    await auth.api.signInEmail({
      body: { email: DEMO_USER.email, password: DEMO_USER.password },
      headers: event.request.headers,
    });
    const cookie = event.cookies
      .getAll()
      .map(({ name, value }) => `${name}=${encodeURIComponent(value)}`)
      .join("; ");
    event.request.headers.set("cookie", cookie);
    return resolve(event);
  };
}
