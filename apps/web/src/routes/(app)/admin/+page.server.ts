import { error, fail } from "@sveltejs/kit";

import { isAdmin } from "#lib/server/admin.js";
import { formText } from "#lib/server/form-text.js";
import { adminOverview } from "#lib/server/jobs/overview.js";
import { approve, createEnrollment, INSTITUTION_MAX, revoke } from "#lib/server/jobs/workers.js";

import type { Actions, PageServerLoad } from "./$types";

function requireAdmin(user: App.Locals["user"]) {
  // A 404, not a 403, so the page does not tell others it exists.
  if (user === undefined || !isAdmin(user)) error(404, "Página no encontrada");
  return user;
}

export const load: PageServerLoad = async ({ locals, url }) => {
  requireAdmin(locals.user);
  const now = new Date();
  return { overview: await adminOverview(now), loadedAt: now, origin: url.origin };
};

export const actions: Actions = {
  enroll: async ({ request, locals }) => {
    requireAdmin(locals.user);

    const institution = formText(await request.formData(), "institution").trim();
    if (institution === "" || institution.length > INSTITUTION_MAX) {
      return fail(400, {
        institution,
        enrollError: `Escriba el nombre de la institución, hasta ${INSTITUTION_MAX} caracteres.`,
      });
    }
    const ours = { userId: null, approved: true } as const;
    return { enrollment: await createEnrollment(institution, ours, new Date()) };
  },

  approve: async ({ request, locals }) => {
    requireAdmin(locals.user);

    const workerId = formText(await request.formData(), "worker_id");
    if (!(await approve(workerId, new Date())))
      return fail(404, { workerError: "No se encontró ese equipo, o ya no tiene acceso." });
    return { approved: workerId };
  },

  revoke: async ({ request, locals }) => {
    requireAdmin(locals.user);

    const workerId = formText(await request.formData(), "worker_id");
    if (!(await revoke(workerId, new Date())))
      return fail(404, { workerError: "No se encontró ese equipo." });
    return { revoked: workerId };
  },
};
