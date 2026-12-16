import { forecastSummaries } from "#lib/server/jobs/service-api.js";

import type { RequestHandler } from "./$types";

export const GET: RequestHandler = ({ request }) => forecastSummaries(request);
