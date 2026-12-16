import { enrollWorker } from "#lib/server/jobs/worker-api.js";

import type { RequestHandler } from "./$types";

export const POST: RequestHandler = ({ request }) => enrollWorker(request, new Date());
