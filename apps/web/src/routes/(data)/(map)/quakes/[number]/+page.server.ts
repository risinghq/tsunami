import { getQuake, quakeNumber } from "#lib/server/quakes.js";

import type { PageServerLoad } from "./$types";

export const load: PageServerLoad = async ({ params }) => ({
  quake: await getQuake(quakeNumber(params.number)),
});
