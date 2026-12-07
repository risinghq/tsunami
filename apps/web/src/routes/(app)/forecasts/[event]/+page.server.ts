import { forecastEvent, getForecast } from "#lib/server/forecasts.js";

import type { PageServerLoad } from "./$types";

export const load: PageServerLoad = async ({ fetch, params }) => ({
  forecast: await getForecast(fetch, forecastEvent(params.event)),
});
