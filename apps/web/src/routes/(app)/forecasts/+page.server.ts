import { listForecasts } from "#lib/server/forecasts.js";

import type { PageServerLoad } from "./$types";

export const load: PageServerLoad = async ({ fetch }) => ({
  forecasts: await listForecasts(fetch),
});
