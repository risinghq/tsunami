import { error, fail, redirect } from "@sveltejs/kit";
import { APIError } from "better-auth/api";

import { newPasswordProblems, type Problems } from "#lib/auth-form.js";
import { auth } from "#lib/server/auth.js";
import { formText } from "#lib/server/form-text.js";
import { mailConfigured } from "#lib/server/mailer.js";

import type { Actions, PageServerLoad } from "./$types";

/** Better Auth opens this page with ?token= after it checked the mailed link, or ?error= when the link was bad. */
export const load: PageServerLoad = ({ url }) => {
  if (!mailConfigured) error(404, "No encontrado");
  const token = url.searchParams.has("error") ? null : url.searchParams.get("token");
  return { token };
};

export const actions: Actions = {
  default: async ({ request, url }) => {
    if (!mailConfigured) error(404, "No encontrado");
    const token = url.searchParams.get("token") ?? "";
    const password = formText(await request.formData(), "password");

    const problems = newPasswordProblems(password);
    if (Object.keys(problems).length > 0) return fail(400, { problems, expired: false });

    try {
      await auth.api.resetPassword({ body: { newPassword: password, token } });
    } catch (e) {
      if (!(e instanceof APIError)) throw e;
      if (e.body?.code === "INVALID_TOKEN") {
        const none: Problems = {};
        return fail(400, { problems: none, expired: true });
      }
      return fail(400, {
        problems: { password: "Elija una contraseña de 8 a 128 caracteres" },
        expired: false,
      });
    }

    redirect(303, "/login?reset=1");
  },
};
