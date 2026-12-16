import { error, fail } from "@sveltejs/kit";

import { isAdmin } from "#lib/server/admin.js";
import { formText } from "#lib/server/form-text.js";
import {
  adminOverview,
  createEnrollment,
  INSTITUTION_MAX,
  remoteWorkers,
  revoke,
} from "#lib/server/jobs/workers.js";

import type { Actions, PageServerLoad } from "./$types";

function requireAdmin(user: App.Locals["user"]): void {
  // A 404, not a 403, so the page does not tell others it exists.
  if (!isAdmin(user)) error(404, "Página no encontrada");
}

export const load: PageServerLoad = async ({ locals }) => {
  requireAdmin(locals.user);
  const now = new Date();
  const [overview, remote] = await Promise.all([adminOverview(now), remoteWorkers(now)]);
  return { overview, remote, loadedAt: now };
};

export const actions: Actions = {
  enroll: async ({ request, locals }) => {
    requireAdmin(locals.user);

    const institution = formText(await request.formData(), "institution").trim();
    if (institution === "" || institution.length > INSTITUTION_MAX) {
      return fail(400, {
        institution,
        enrollError: `Escribe el nombre de la institución, hasta ${INSTITUTION_MAX} caracteres.`,
      });
    }
    return { enrollment: await createEnrollment(institution, new Date()) };
  },

  revoke: async ({ request, locals }) => {
    requireAdmin(locals.user);

    const workerId = formText(await request.formData(), "worker_id");
    if (!(await revoke(workerId, new Date())))
      return fail(404, { revokeError: "No se pudo revocar." });
    return { revoked: workerId };
  },
};
