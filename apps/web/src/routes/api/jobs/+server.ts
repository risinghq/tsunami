import { submitJob } from "#lib/server/jobs/service-api.js";

import type { RequestHandler } from "./$types";

export const POST: RequestHandler = ({ request }) => submitJob(request, new Date());
