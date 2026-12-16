import { error } from "@sveltejs/kit";

import { getSimulation } from "#lib/server/simulations.js";

import type { PageServerLoad } from "./$types";

export const load: PageServerLoad = async ({ params, locals }) => {
  const user = locals.user;
  if (!user) error(401);

  const sim = await getSimulation(user.id, params.id, new Date());
  if (!sim) error(404, "Simulación no encontrada");

  return { sim };
};
