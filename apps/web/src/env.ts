import { building } from "$app/env";
import { defineEnvVars } from "@sveltejs/kit/env";
import { z } from "zod";

/** Preview mode supplies defaults for service variables. */
const previewing = process.env.TSDHN_PREVIEW === "1";

const schema = (fallback: string) =>
  building || previewing ? z.string().default(fallback) : z.string();

export const variables = defineEnvVars({
  ORIGIN: { schema: schema("http://localhost:3000") },
  BETTER_AUTH_SECRET: { schema: schema("tsdhn-build-secret") },
  // The preview launcher passes no database URL.
  DATABASE_URL: {
    schema: previewing ? z.string().optional() : schema("postgres://localhost/test"),
  },
  COMPUTE_API_URL: { schema: schema("http://localhost:8000") },
  COMPUTE_API_TOKEN: { schema: schema("tsdhn-build-token") },
  TSDHN_PREVIEW: { schema: z.string().optional() },
  // A sign-in provider is offered only when both its client id and secret are set.
  GOOGLE_CLIENT_ID: { schema: z.string().optional() },
  GOOGLE_CLIENT_SECRET: { schema: z.string().optional() },
  GITHUB_CLIENT_ID: { schema: z.string().optional() },
  GITHUB_CLIENT_SECRET: { schema: z.string().optional() },
  // Password recovery is offered only when both are set. SMTP_URL is a
  // nodemailer URL, as smtps://user:password@smtp.example.com:465.
  SMTP_URL: { schema: z.string().optional() },
  MAIL_FROM: { schema: z.string().optional() },
  // Comma-separated emails that may open /admin. Preview admits its demo user.
  ADMIN_EMAILS: {
    schema: previewing ? z.string().default("demo@tsdhn.test") : z.string().optional(),
  },
});
