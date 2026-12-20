import { error } from "@sveltejs/kit";

import { getSimulation } from "#lib/server/simulations.js";

import type { RequestHandler } from "./$types";

/** The run's progress, which its page polls while it is queued or running. */
export const GET: RequestHandler = async ({ params, locals }) => {
  if (!locals.user) error(401);
  const sim = await getSimulation(locals.user.id, params.id, new Date());
  if (!sim) error(404);
  return Response.json(
    {
      status: sim.status,
      details: sim.details,
      step: sim.step,
      step_index: sim.stepIndex,
      total_steps: sim.totalSteps,
      step_fraction: sim.stepFraction,
      calculation: sim.calculation,
      travel_times: sim.travelTimes,
      error: sim.error,
      outputs: sim.outputs,
    },
    { headers: { "cache-control": "no-store" } },
  );
};
