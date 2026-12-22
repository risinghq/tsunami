import { error } from "@sveltejs/kit";

import { openSimulation } from "#lib/server/simulations.js";

import type { RequestHandler } from "./$types";

/** The run's progress, which its page polls while it is queued or running. */
export const GET: RequestHandler = async ({ params, locals }) => {
  const sim = await openSimulation(locals.user?.id ?? null, params.id, new Date());
  if (!sim) error(locals.user ? 404 : 401);
  return Response.json(
    {
      status: sim.status,
      details: sim.details,
      jobs: sim.jobs,
      calculation: sim.calculation,
      travel_times: sim.travelTimes,
      error: sim.error,
      outputs: sim.outputs,
    },
    { headers: { "cache-control": "no-store" } },
  );
};
