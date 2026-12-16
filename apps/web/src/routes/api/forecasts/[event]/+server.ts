import { storeForecast } from "#lib/server/jobs/service-api.js";

import type { RequestHandler } from "./$types";

export const PUT: RequestHandler = ({ params, request }) => storeForecast(request, params.event);
