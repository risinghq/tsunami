import { error, redirect } from "@sveltejs/kit";

import { safeRedirectPath } from "#lib/redirect.js";
import { auth, socialProviders } from "#lib/server/auth.js";
import { AUTHORIZE_ORIGINS } from "#lib/server/social-providers.js";

import type { RequestHandler } from "./$types";

// A plain form post, so provider sign-in works without JavaScript. Better Auth
// sets the state cookie through the SvelteKit cookie plugin and answers with
// the provider's authorization URL.
export const POST: RequestHandler = async ({ params, request, url }) => {
  const provider = socialProviders.find((name) => name === params.provider);
  if (provider === undefined) error(404, "Proveedor desconocido");

  const redirectTo = url.searchParams.get("redirectTo");
  const back = redirectTo === null ? "" : `?redirectTo=${encodeURIComponent(redirectTo)}`;
  const { url: authorize } = await auth.api.signInSocial({
    body: {
      provider,
      callbackURL: safeRedirectPath(redirectTo),
      errorCallbackURL: `/login${back}`,
      disableRedirect: true,
    },
    headers: request.headers,
  });
  if (authorize === undefined || authorize === "") error(502, "El proveedor no respondió");

  redirect(303, authorize, { external: AUTHORIZE_ORIGINS });
};
