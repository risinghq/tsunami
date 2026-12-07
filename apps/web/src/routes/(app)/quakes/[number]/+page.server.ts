import { getQuake, quakeNumber } from "#lib/server/quakes.js";

import type { PageServerLoad } from "./$types";

export const load: PageServerLoad = async ({ fetch, params }) => ({
  quake: await getQuake(fetch, quakeNumber(params.number)),
});
