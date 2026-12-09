import { fail, redirect } from "@sveltejs/kit";
import { APIError } from "better-auth/api";

import { signUpProblems, type Problems } from "#lib/auth-form.js";
import { safeRedirectPath } from "#lib/redirect.js";
import { auth, socialProviders } from "#lib/server/auth.js";
import { formText } from "#lib/server/form-text.js";

import type { Actions, PageServerLoad } from "./$types";

export const load: PageServerLoad = ({ locals, url }) => {
  if (locals.user) redirect(303, safeRedirectPath(url.searchParams.get("redirectTo")));
  return { providers: socialProviders };
};

/** Better Auth's refusal as a problem on the field it concerns. */
function refusal(error: APIError): {
  problems: Problems;
  existing: boolean;
} {
  const code = error.body?.code ?? "";
  if (code.startsWith("USER_ALREADY_EXISTS")) {
    return { problems: { email: "Ya existe una cuenta con este correo" }, existing: true };
  }
  if (code.startsWith("PASSWORD_")) {
    return {
      problems: { password: "Elija una contraseña de 8 a 128 caracteres" },
      existing: false,
    };
  }
  return { problems: { email: "No se pudo crear la cuenta con este correo" }, existing: false };
}

export const actions: Actions = {
  default: async ({ request, url }) => {
    const form = await request.formData();
    const name = formText(form, "name").trim();
    const email = formText(form, "email").trim();
    const password = formText(form, "password");

    const problems = signUpProblems(name, email, password);
    if (Object.keys(problems).length > 0) {
      return fail(400, { name, email, problems, existing: false });
    }

    try {
      await auth.api.signUpEmail({ body: { name, email, password }, headers: request.headers });
    } catch (e) {
      if (e instanceof APIError) return fail(400, { name, email, ...refusal(e) });
      throw e;
    }

    redirect(303, safeRedirectPath(url.searchParams.get("redirectTo"), "/new"));
  },
};
