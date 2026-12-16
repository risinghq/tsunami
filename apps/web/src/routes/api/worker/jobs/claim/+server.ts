import { claimJob } from "#lib/server/jobs/worker-api.js";

import type { RequestHandler } from "./$types";

export const POST: RequestHandler = ({ request }) => claimJob(request);
