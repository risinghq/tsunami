import { error, fail, redirect } from "@sveltejs/kit";

import { isVisibility } from "#lib/schema/visibility.js";
import { openSimulation, shareSimulation } from "#lib/server/simulations.js";

import type { Actions, PageServerLoad } from "./$types";

export const load: PageServerLoad = async ({ params, locals, url, setHeaders }) => {
  const sim = await openSimulation(locals.user?.id ?? null, params.id, new Date());
  if (!sim) {
    if (!locals.user) redirect(303, `/login?redirectTo=${encodeURIComponent(url.pathname)}`);
    error(404, "Simulación no encontrada");
  }
  // Only a run listed in the gallery is for search engines.
  if (sim.visibility !== "public") setHeaders({ "x-robots-tag": "noindex" });

  return { sim };
};

export const actions: Actions = {
  share: async ({ params, locals, request }) => {
    if (!locals.user) error(401);
    const visibility = (await request.formData()).get("visibility");
    if (!isVisibility(visibility)) return fail(400, { shareError: "Elija quién puede verla." });
    if (!(await shareSimulation(locals.user.id, params.id, visibility))) error(404);
    return { shared: visibility };
  },
};
