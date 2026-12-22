import { fail, redirect } from "@sveltejs/kit";
import { superValidate } from "sveltekit-superforms/server";
import { zod4 } from "sveltekit-superforms/adapters";

import {
  defaultEarthquake,
  type EarthquakeForm,
  earthquakeFromParams,
  earthquakeFromQuake,
} from "#lib/schema/earthquake.js";
import {
  simulationFromEarthquake,
  simulationFromInput,
  simulationSchema,
  toSimulationInput,
} from "#lib/schema/simulation.js";
import { getQuake, quakeNumber } from "#lib/server/quakes.js";
import { openSimulation, submitSimulation } from "#lib/server/simulations.js";

import type { Actions, PageServerLoad } from "./$types";

export const load: PageServerLoad = async ({ locals, url }) => {
  const from = url.searchParams.get("from");
  // The user's own run, or one shared with them, repeated as a starting point.
  const past =
    from !== null && locals.user
      ? await openSimulation(locals.user.id, from, new Date())
      : undefined;
  const values = past
    ? simulationFromInput(past.params, past.model)
    : simulationFromEarthquake(await startingEarthquake(url.searchParams));

  return { form: await superValidate(values, zod4(simulationSchema)) };
};

/**
 * An IGP report named by `?quake=` fills the form, then a source carried in
 * the link (the landing page's estimate), then the default source.
 */
async function startingEarthquake(params: URLSearchParams): Promise<EarthquakeForm> {
  const quake = params.get("quake");
  if (quake !== null) return earthquakeFromQuake(await getQuake(quakeNumber(quake)));
  return earthquakeFromParams(params) ?? defaultEarthquake();
}

export const actions: Actions = {
  default: async ({ request, locals }) => {
    const user = locals.user;
    if (!user) redirect(303, "/login");

    const form = await superValidate(request, zod4(simulationSchema));
    if (!form.valid) return fail(400, { form });

    const id = await submitSimulation(
      user.id,
      toSimulationInput(form.data),
      form.data.model,
      new Date(),
    );
    redirect(303, `/simulations/${id}`);
  },
};
