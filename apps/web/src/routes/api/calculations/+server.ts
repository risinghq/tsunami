import { error } from "@sveltejs/kit";

import { earthquakeSchema, toEarthquakeInput } from "#lib/schema/earthquake.js";
import { computeClient } from "#lib/server/compute-api.js";
import { allowVisitorEstimate } from "#lib/server/rate-limit.js";

import type { RequestHandler } from "./$types";

// The estimate is the landing page's tool, so visitors may ask for one too,
// within a per-address limit.
export const POST: RequestHandler = async ({ request, locals, fetch, getClientAddress }) => {
  if (!locals.user && !(await allowVisitorEstimate(getClientAddress()))) {
    error(429, "Demasiadas consultas. Espere un minuto.");
  }

  const parsed = earthquakeSchema.safeParse(await request.json().catch(() => null));
  if (!parsed.success) error(400, parsed.error.issues[0]?.message ?? "Datos no válidos");

  const client = computeClient(fetch);
  const { data, error: apiError } = await client.POST("/api/v1/calculations", {
    body: toEarthquakeInput(parsed.data),
  });

  if (apiError !== undefined || data === undefined) error(502, "No se pudo calcular el estimado.");
  return Response.json(data);
};
