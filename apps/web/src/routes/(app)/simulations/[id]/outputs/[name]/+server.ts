import { error } from "@sveltejs/kit";

import { outputKey } from "#lib/server/jobs/output-specs.js";
import { MISSING, runFile } from "#lib/server/run-files.js";
import { getSimulation } from "#lib/server/simulations.js";

import type { RequestHandler } from "./$types";

export const GET: RequestHandler = async ({ params, locals }) => {
  if (!locals.user) error(401);

  const sim = await getSimulation(locals.user.id, params.id, new Date());
  if (!sim) error(404);
  if (sim.outputsExpiredAt) error(410, "Los archivos de esta simulación se eliminaron.");
  if (!sim.outputs.includes(params.name)) error(404, MISSING);

  // A run's outputs never change once it lists them.
  return runFile(sim, params.name, {
    key: (spec) => outputKey(sim.id, spec),
    filename: (spec) => spec.filename,
    cacheControl: "private, max-age=3600, immutable",
  });
};
