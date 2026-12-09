import { fail, redirect } from "@sveltejs/kit";
import { APIError } from "better-auth/api";

import { signInProblems, type Problems } from "#lib/auth-form.js";
import { safeRedirectPath } from "#lib/redirect.js";
import { auth, socialProviders } from "#lib/server/auth.js";
import { formText } from "#lib/server/form-text.js";
import { mailConfigured } from "#lib/server/mailer.js";
import { signInErrorMessage } from "#lib/sign-in-error.js";

import type { Actions, PageServerLoad } from "./$types";

export const load: PageServerLoad = ({ locals, url }) => {
  if (locals.user) redirect(303, safeRedirectPath(url.searchParams.get("redirectTo")));
  return {
    providers: socialProviders,
    providerError: signInErrorMessage(url.searchParams.get("error")),
    recovery: mailConfigured,
    passwordChanged: url.searchParams.has("reset"),
  };
};

export const actions: Actions = {
  default: async ({ request, url }) => {
    const form = await request.formData();
    const email = formText(form, "email").trim();
    const password = formText(form, "password");

    const problems = signInProblems(email, password);
    if (Object.keys(problems).length > 0) return fail(400, { email, problems });

    try {
      await auth.api.signInEmail({ body: { email, password }, headers: request.headers });
    } catch (e) {
      if (e instanceof APIError) {
        // One problem for both fields: naming the wrong one tells a stranger the email has an account.
        const wrong: Problems = { email: "El correo o la contraseña no son correctos" };
        return fail(400, { email, problems: wrong });
      }
      throw e;
    }

    redirect(303, safeRedirectPath(url.searchParams.get("redirectTo")));
  },
};
