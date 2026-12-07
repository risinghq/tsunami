import { error } from "@sveltejs/kit";

import { isAdmin } from "#lib/server/admin.js";
import { computeClient } from "#lib/server/compute-api.js";

import type { PageServerLoad } from "./$types";

export const load: PageServerLoad = async ({ locals, fetch }) => {
  // A 404, not a 403, so the page does not tell others it exists.
  if (!isAdmin(locals.user)) error(404, "Página no encontrada");

  const { data } = await computeClient(fetch).GET("/api/v1/admin/overview");
  if (data === undefined) error(502, "El servicio de cálculo no responde.");
  return { overview: data, loadedAt: new Date() };
};
