import { error } from "@sveltejs/kit";

import { earthquakeSchema, toEarthquakeInput } from "#lib/schema/earthquake.js";
import { estimate } from "#lib/server/estimate/index.js";
import { allowVisitorEstimate } from "#lib/server/rate-limit.js";

import type { RequestHandler } from "./$types";

// The estimate is the landing page's tool, so visitors may ask for one too,
// within a per-address limit.
export const POST: RequestHandler = async ({ request, locals, getClientAddress }) => {
  if (!locals.user && !(await allowVisitorEstimate(getClientAddress()))) {
    error(429, "Demasiadas consultas. Espere un minuto.");
  }

  const parsed = earthquakeSchema.safeParse(await request.json().catch(() => null));
  if (!parsed.success) error(400, parsed.error.issues[0]?.message ?? "Datos no válidos");

  return Response.json(await estimate(toEarthquakeInput(parsed.data)));
};
