import { error } from "@sveltejs/kit";

import { quakeDetailSchema } from "#lib/schema/quake.js";
import { putQuake, quakeNumber } from "#lib/server/quakes.js";
import { requireService } from "#lib/server/service-auth.js";

import type { RequestHandler } from "./$types";

// The quakes service uploads the grids first, so a published summary never
// lists a grid R2 does not hold.
export const PUT: RequestHandler = async ({ request, params }) => {
  await requireService(request);
  const number = quakeNumber(params.number);
  const parsed = quakeDetailSchema.safeParse(await request.json().catch(() => null));
  if (!parsed.success) error(422, parsed.error.issues[0]?.message ?? "Invalid quake");
  if (parsed.data.number !== number) error(422, "Quake number does not match the path");
  await putQuake(parsed.data);
  return new Response(null, { status: 204 });
};
