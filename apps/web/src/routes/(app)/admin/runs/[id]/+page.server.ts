import { error } from "@sveltejs/kit";

import { requireAdmin } from "#lib/server/admin.js";
import { runReport } from "#lib/server/jobs/overview.js";

import type { PageServerLoad } from "./$types";

export const load: PageServerLoad = async ({ locals, params }) => {
  requireAdmin(locals.user);
  const report = await runReport(params.id);
  if (report === null) error(404, "Simulación no encontrada");
  return { report, loadedAt: new Date() };
};
