import { listQuakes } from "#lib/server/quakes.js";

import type { PageServerLoad } from "./$types";

export const load: PageServerLoad = async ({ fetch }) => ({ quakes: await listQuakes(fetch) });
