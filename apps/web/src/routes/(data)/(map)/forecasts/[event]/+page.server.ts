import { forecastEvent, getForecast } from "#lib/server/forecasts.js";

import type { PageServerLoad } from "./$types";

export const load: PageServerLoad = async ({ params }) => ({
  forecast: await getForecast(forecastEvent(params.event)),
});
