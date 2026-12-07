import {
  BETTER_AUTH_SECRET,
  GITHUB_CLIENT_ID,
  GITHUB_CLIENT_SECRET,
  GOOGLE_CLIENT_ID,
  GOOGLE_CLIENT_SECRET,
  ORIGIN,
  TSDHN_PREVIEW,
} from "$app/env/private";
import { betterAuth } from "better-auth/minimal";
import { drizzleAdapter } from "@better-auth/drizzle-adapter";
import { sveltekitCookies } from "better-auth/svelte-kit";
import { getRequestEvent } from "$app/server";
import { db } from "#lib/server/db/index.js";
import { configuredProviders } from "#lib/server/social-providers.js";

const social = configuredProviders({
  google: { clientId: GOOGLE_CLIENT_ID, clientSecret: GOOGLE_CLIENT_SECRET },
  github: { clientId: GITHUB_CLIENT_ID, clientSecret: GITHUB_CLIENT_SECRET },
});

/** The sign-in providers this deployment offers, in the order the pages show them. */
export const socialProviders = social.names;

export const auth = betterAuth({
  // Preview requests may use any host name.
  baseURL:
    TSDHN_PREVIEW === "1" ? { allowedHosts: ["*"], protocol: "http", fallback: ORIGIN } : ORIGIN,
  secret: BETTER_AUTH_SECRET,
  database: drizzleAdapter(db, { provider: "pg" }),
  emailAndPassword: { enabled: true },
  // Better Auth joins a provider account to an existing user only when both the
  // provider and the local user have verified the email. Password sign-ups are
  // never verified here, so such a sign-in fails with account_not_linked
  // instead of handing the account to whoever controls the provider login.
  socialProviders: social.config,
  plugins: [sveltekitCookies(getRequestEvent)],
});
