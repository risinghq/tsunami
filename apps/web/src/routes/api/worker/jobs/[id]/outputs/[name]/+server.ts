import { putOutput } from "#lib/server/jobs/worker-api.js";

import type { RequestHandler } from "./$types";

export const PUT: RequestHandler = ({ params, request, url }) =>
  putOutput(params.id, params.name, request, url.searchParams.get("lease"));
