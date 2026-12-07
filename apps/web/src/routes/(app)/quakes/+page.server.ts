import { error } from "@sveltejs/kit";

import { listQuakes } from "#lib/server/quakes.js";

import type { PageServerLoad } from "./$types";

export const load: PageServerLoad = async ({ locals, fetch }) => {
  if (!locals.user) error(401);
  return { quakes: await listQuakes(fetch) };
};
