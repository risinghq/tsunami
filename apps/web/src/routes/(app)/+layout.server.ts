import { redirect } from "@sveltejs/kit";

import { viewer } from "#lib/server/admin.js";

import type { LayoutServerLoad } from "./$types";

export const load: LayoutServerLoad = ({ locals, url }) => {
  if (!locals.user) {
    redirect(303, `/login?redirectTo=${encodeURIComponent(url.pathname + url.search)}`);
  }
  return { user: viewer(locals.user) };
};
