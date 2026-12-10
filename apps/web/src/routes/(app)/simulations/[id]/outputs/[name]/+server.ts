import { error } from "@sveltejs/kit";

import { assertOutputAccessible } from "#lib/server/outputs.js";
import { relayStoredFile } from "#lib/server/stored-file.js";

import type { RequestHandler } from "./$types";

export const GET: RequestHandler = async ({ params, locals, fetch, request }) => {
  if (!locals.user) error(401);

  const sim = await locals.simulationRepository.getSimulation(locals.user.id, params.id);
  assertOutputAccessible(sim, params.name);

  return relayStoredFile(
    fetch,
    `/api/v1/jobs/${encodeURIComponent(sim.id)}/outputs/${encodeURIComponent(params.name)}`,
    {
      refusals: { 410: "Los archivos de esta simulación se eliminaron." },
      request,
      // A finished job's outputs never change; only its owner may keep a copy.
      cacheControl: "private, max-age=604800, immutable",
    },
  );
};
