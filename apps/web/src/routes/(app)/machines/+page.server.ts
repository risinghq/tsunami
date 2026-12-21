import { error, fail } from "@sveltejs/kit";

import { isAdmin } from "#lib/server/admin.js";
import { formText } from "#lib/server/form-text.js";
import { lentBy } from "#lib/server/jobs/overview.js";
import {
  createEnrollment,
  INSTITUTION_MAX,
  PENDING_MAX,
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

    const issuer = { userId: user.id, approved: isAdmin(user), pendingMax: PENDING_MAX };
    const created = await createEnrollment(institution, issuer, new Date());
    if (created === null) {
      return fail(429, {
        institution,
        createError: `Ya tiene ${PENDING_MAX} comandos sin usar o equipos sin aprobar. Espere la aprobación, retire un equipo o deje que los comandos venzan.`,
      });
    }
    return { enrollment: created };
  },

  remove: async ({ request, locals }) => {
    const user = requireUser(locals.user);
    const workerId = formText(await request.formData(), "worker_id");
    if (!(await revoke(workerId, new Date(), user.id)))
      return fail(404, { removeError: "No se encontró ese equipo entre los suyos." });
    return { removed: workerId };
  },
};
