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
import { renderResetMail } from "@tsdhn/mail";
import { sveltekitCookies } from "better-auth/svelte-kit";
import { getRequestEvent } from "$app/server";
import { db } from "#lib/server/db/index.js";
import { sendMail } from "#lib/server/mailer.js";
import { markEmailProven } from "#lib/server/password-reset.js";
import { dropUnprovenPassword } from "#lib/server/provider-claim.js";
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
  database: drizzleAdapter(db, { provider: "sqlite" }),
  emailAndPassword: {
    enabled: true,
    sendResetPassword: ({ user, url }) => {
      sendMail(user.email, renderResetMail(url));
      return Promise.resolve();
    },
    // A reset may follow a stolen password, so it ends every open session.
    revokeSessionsOnPasswordReset: true,
    onPasswordReset: ({ user }) => markEmailProven(user.id),
  },
  socialProviders: social.config,
  // A password sign-up is never verified (only a password reset proves the
  // email), so a provider sign-in with a verified email may join the user of that email.
  // dropUnprovenPassword then removes the password whoever registered it set,
  // which closes the account to someone who signed up first with a stranger's
  // address. A provider that reports the email unverified still fails with
  // account_not_linked.
  account: { accountLinking: { enabled: true, requireLocalEmailVerified: false } },
  databaseHooks: {
    account: {
      create: {
        before: async (account, context) => {
          if (context) await dropUnprovenPassword(account, context.context.internalAdapter);
        },
      },
    },
  },
  plugins: [sveltekitCookies(getRequestEvent)],
});
