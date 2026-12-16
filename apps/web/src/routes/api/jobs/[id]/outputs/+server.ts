import { jobOutputs } from "#lib/server/jobs/service-api.js";

import type { RequestHandler } from "./$types";

export const GET: RequestHandler = ({ params, request }) =>
  jobOutputs(request, params.id, new Date());
