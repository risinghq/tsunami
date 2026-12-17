import { forecastEvent, forecastFile } from "#lib/server/forecasts.js";

import type { RequestHandler } from "./$types";

export const GET: RequestHandler = ({ params }) =>
  forecastFile(forecastEvent(params.event), params.name);
