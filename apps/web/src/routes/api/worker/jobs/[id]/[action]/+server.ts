import { jobAction } from "#lib/server/jobs/worker-api.js";

import type { RequestHandler } from "./$types";

export const POST: RequestHandler = ({ params, request, url }) =>
  jobAction(params.id, params.action, request, url.origin);
