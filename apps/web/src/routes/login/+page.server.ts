import { fail, redirect } from "@sveltejs/kit";
import { APIError } from "better-auth/api";

import { safeRedirectPath } from "#lib/redirect.js";
import { auth, socialProviders } from "#lib/server/auth.js";
import { formText } from "#lib/server/form-text.js";
import { signInErrorMessage } from "#lib/sign-in-error.js";

import type { Actions, PageServerLoad } from "./$types";

export const load: PageServerLoad = ({ locals, url }) => {
  if (locals.user) redirect(303, safeRedirectPath(url.searchParams.get("redirectTo")));
  return {
    providers: socialProviders,
    providerError: signInErrorMessage(url.searchParams.get("error")),
  };
};

export const actions: Actions = {
  default: async ({ request, url }) => {
    const form = await request.formData();
    const email = formText(form, "email");
    const password = formText(form, "password");

    if (email === "" || password === "") {
      return fail(400, { email, message: "Escriba su correo y su contraseña." });
    }

    try {
      await auth.api.signInEmail({ body: { email, password }, headers: request.headers });
    } catch (e) {
      if (e instanceof APIError) {
        return fail(400, { email, message: "Correo o contraseña incorrectos." });
      }
      throw e;
    }

    redirect(303, safeRedirectPath(url.searchParams.get("redirectTo")));
  },
};
