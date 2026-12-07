import { error, fail } from "@sveltejs/kit";

import { isAdmin } from "#lib/server/admin.js";
import { computeClient } from "#lib/server/compute-api.js";
import { formText } from "#lib/server/form-text.js";

import type { Actions, PageServerLoad } from "./$types";

const INSTITUTION_MAX = 80;

function requireAdmin(user: App.Locals["user"]): void {
  // A 404, not a 403, so the page does not tell others it exists.
  if (!isAdmin(user)) error(404, "Página no encontrada");
}

export const load: PageServerLoad = async ({ locals, fetch }) => {
  requireAdmin(locals.user);

  const client = computeClient(fetch);
  const [overview, remote] = await Promise.all([
    client.GET("/api/v1/admin/overview"),
    client.GET("/api/v1/admin/remote-workers"),
  ]);
  if (overview.data === undefined || remote.data === undefined) {
    error(502, "El servicio de cálculo no responde.");
  }
  return { overview: overview.data, remote: remote.data, loadedAt: new Date() };
};

export const actions: Actions = {
  enroll: async ({ request, locals, fetch }) => {
    requireAdmin(locals.user);

    const institution = formText(await request.formData(), "institution").trim();
    if (institution === "" || institution.length > INSTITUTION_MAX) {
      return fail(400, {
        institution,
        enrollError: `Escribe el nombre de la institución, hasta ${INSTITUTION_MAX} caracteres.`,
      });
    }

    const { data } = await computeClient(fetch).POST("/api/v1/admin/enrollments", {
      body: { institution },
    });
    if (data === undefined)
      return fail(502, { institution, enrollError: "No se pudo crear el código." });
    return { enrollment: data };
  },

  revoke: async ({ request, locals, fetch }) => {
    requireAdmin(locals.user);

    const workerId = formText(await request.formData(), "worker_id");
    const { response } = await computeClient(fetch).POST(
      "/api/v1/admin/remote-workers/{worker_id}/revoke",
      {
        params: { path: { worker_id: workerId } },
      },
    );
    if (!response.ok)
      return fail(response.status === 404 ? 404 : 502, { revokeError: "No se pudo revocar." });
    return { revoked: workerId };
  },
};
