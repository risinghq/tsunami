import type { Handle, HandleFetch } from "@sveltejs/kit/hooks";
import { sequence } from "@sveltejs/kit/hooks";
import { env } from "cloudflare:workers";
import { building, dev } from "$app/env";
import { COMPUTE_API_TOKEN, COMPUTE_API_URL, TSDHN_PREVIEW } from "$app/env/private";
import { auth } from "#lib/server/auth.js";
import { computeClient } from "#lib/server/compute-api.js";
import { db } from "#lib/server/db/index.js";
import { preparePreviewDatabase } from "#lib/server/preview/database.js";
import { createPreviewHandle } from "#lib/server/preview/hook.js";
import { createSimulationRepository } from "#lib/server/simulation-repository.js";
import { svelteKitHandler } from "better-auth/svelte-kit";

const handleBetterAuth: Handle = async ({ event, resolve }) => {
  event.locals.simulationRepository = createSimulationRepository(db, () =>
    computeClient(event.fetch),
  );

  const session = await auth.api.getSession({ headers: event.request.headers });

  if (session) {
    event.locals.session = session.session;
    event.locals.user = session.user;
  }

  return svelteKitHandler({ event, resolve, auth, building });
};

// `dev` is false in a build, which drops the preview code from the Worker.
export const handle: Handle =
  dev && TSDHN_PREVIEW === "1"
    ? sequence(
        createPreviewHandle({
          auth,
          computeApiToken: COMPUTE_API_TOKEN,
          prepareDatabase: preparePreviewDatabase,
        }),
        handleBetterAuth,
      )
    : handleBetterAuth;

/** The deployed Worker reaches the compute API only through its private network binding. */
export const handleFetch: HandleFetch = ({ request, fetch }) =>
  !dev && request.url.startsWith(`${COMPUTE_API_URL}/`)
    ? env.COMPUTE.fetch(request)
    : fetch(request);
