import { listQuakes } from "#lib/server/quakes.js";
import { requireService } from "#lib/server/service-auth.js";

import type { RequestHandler } from "./$types";

export const GET: RequestHandler = async ({ request }) => {
  await requireService(request);
  return Response.json({ quakes: await listQuakes() });
};
