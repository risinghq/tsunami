import { error, fail } from "@sveltejs/kit";
import { APIError } from "better-auth/api";

import { emailProblems, type Problems } from "#lib/auth-form.js";
import { auth } from "#lib/server/auth.js";
import { formText } from "#lib/server/form-text.js";
import { mailConfigured } from "#lib/server/mailer.js";
import { allowResetMail } from "#lib/server/rate-limit.js";

import type { Actions, PageServerLoad } from "./$types";

export const load: PageServerLoad = () => {
  if (!mailConfigured) error(404, "No encontrado");
};

export const actions: Actions = {
  default: async ({ request }) => {
    if (!mailConfigured) error(404, "No encontrado");
    const email = formText(await request.formData(), "email").trim();

    const problems = emailProblems(email);
    if (Object.keys(problems).length > 0) return fail(400, { email, problems, sent: null });

    // The answer is the same whether or not the address has an account, and
    // whether or not the limit held the mail back.
    if (allowResetMail(email.toLowerCase())) {
      try {
        await auth.api.requestPasswordReset({ body: { email, redirectTo: "/reset-password" } });
      } catch (e) {
        if (!(e instanceof APIError)) throw e;
        console.error("password reset request refused", e.body?.code);
      }
    }
    return { email, problems: {} as Problems, sent: email };
  },
};
