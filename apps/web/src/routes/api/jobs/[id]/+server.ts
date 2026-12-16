import { jobState } from "#lib/server/jobs/service-api.js";

import type { RequestHandler } from "./$types";

export const GET: RequestHandler = ({ params, request }) =>
  jobState(request, params.id, new Date());
