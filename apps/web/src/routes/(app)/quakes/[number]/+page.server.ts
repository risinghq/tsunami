import { error } from "@sveltejs/kit";

import { getQuake, quakeNumber } from "#lib/server/quakes.js";

import type { PageServerLoad } from "./$types";

export const load: PageServerLoad = async ({ locals, fetch, params }) => {
  if (!locals.user) error(401);
  return { quake: await getQuake(fetch, quakeNumber(params.number)) };
};
