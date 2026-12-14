import type { Handle } from "@sveltejs/kit/hooks";

import type { auth as Auth } from "#lib/server/auth.js";

import { DEMO_USER } from "./canned.js";
import { COMPUTE_STUB_PREFIX, createComputeStub, FILES_PREFIX } from "./compute-stub.js";
import { FORECAST_FILES_PREFIX } from "./forecast-events.js";
import { QUAKE_FILES_PREFIX } from "./quake-routes.js";
import { seededJobs } from "./seeded.js";

/** These pages remain signed out. All other pages sign in the demo user first. The landing page is
 * here because a signed-in user is redirected past it. */
const SIGNED_OUT_PAGES = new Set(["/", "/login", "/signup", "/forgot-password", "/reset-password"]);
/** Public pages keep whatever session the visitor has, so a reviewer sees them as a reader does. */
const PUBLIC_PREFIXES = ["/quakes", "/forecasts", "/docs"];

interface Options {
  auth: typeof Auth;
  computeApiToken: string;
  /** Fills the database with rows dated relative to `now`. */
  prepareDatabase: (now: number) => Promise<void>;
}

/** Serve the compute stub and sign in the demo user for other pages. */
export function createPreviewHandle({ auth, computeApiToken, prepareDatabase }: Options): Handle {
  const now = Date.now();
  const stub = createComputeStub({ token: computeApiToken, jobs: seededJobs(now) });
  let prepared: Promise<void> | undefined;

  return async ({ event, resolve }) => {
    const { pathname } = event.url;
    if (pathname.startsWith(COMPUTE_STUB_PREFIX)) return stub.handle(event.request);
    if (pathname.startsWith(FILES_PREFIX)) return stub.file(pathname);
    if (pathname.startsWith(QUAKE_FILES_PREFIX)) return stub.quakeFile(pathname);
    if (pathname.startsWith(FORECAST_FILES_PREFIX)) return stub.forecastFile(pathname);

    await (prepared ??= prepareDatabase(now));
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
