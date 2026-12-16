import { error, fail } from "@sveltejs/kit";

import { isAdmin } from "#lib/server/admin.js";
import { formText } from "#lib/server/form-text.js";
import {
  createEnrollment,
  INSTITUTION_MAX,
  lentBy,
  OPEN_CODES_MAX,
  revoke,
} from "#lib/server/jobs/workers.js";

import type { Actions, PageServerLoad } from "./$types";

function requireUser(user: App.Locals["user"]) {
  if (user === undefined) error(401);
  return user;
}

export const load: PageServerLoad = async ({ locals, url }) => {
  const user = requireUser(locals.user);
  const now = new Date();
  return { lent: await lentBy(user.id, now), loadedAt: now, origin: url.origin };
};

export const actions: Actions = {
  create: async ({ request, locals }) => {
    const user = requireUser(locals.user);
    const institution = formText(await request.formData(), "institution").trim();
    if (institution === "" || institution.length > INSTITUTION_MAX) {
      return fail(400, {
        institution,
        createError: `Escriba quién aporta el equipo, hasta ${INSTITUTION_MAX} caracteres.`,
      });
    }

    const now = new Date();
    const { open_enrollments } = await lentBy(user.id, now);
    if (open_enrollments.length >= OPEN_CODES_MAX) {
      return fail(429, {
        institution,
        createError: `Ya tiene ${OPEN_CODES_MAX} comandos sin usar. Úselos o espere a que venzan.`,
      });
    }

    const issuer = { userId: user.id, approved: isAdmin(user) };
    return { enrollment: await createEnrollment(institution, issuer, now) };
  },

  remove: async ({ request, locals }) => {
    const user = requireUser(locals.user);
    const workerId = formText(await request.formData(), "worker_id");
    if (!(await revoke(workerId, new Date(), user.id)))
      return fail(404, { removeError: "No se encontró ese equipo entre los suyos." });
    return { removed: workerId };
  },
};
