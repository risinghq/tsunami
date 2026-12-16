import type { Handle } from "@sveltejs/kit/hooks";
import { sequence } from "@sveltejs/kit/hooks";
import { building, dev } from "$app/env";
import { TSDHN_PREVIEW } from "$app/env/private";
import { auth } from "#lib/server/auth.js";
import { preparePreview } from "#lib/server/preview/database.js";
import { createPreviewHandle } from "#lib/server/preview/hook.js";
import { svelteKitHandler } from "better-auth/svelte-kit";

const handleBetterAuth: Handle = async ({ event, resolve }) => {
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
    ? sequence(createPreviewHandle({ auth, prepare: preparePreview }), handleBetterAuth)
    : handleBetterAuth;
