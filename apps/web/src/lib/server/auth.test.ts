import { describe, expect, it, vi } from "vitest";

// Google has credentials and GitHub has none, as on a deployment that set up
// only one OAuth client.
vi.mock("$app/env/private", () => ({
  BETTER_AUTH_SECRET: "a-test-secret-that-is-long-enough-for-better-auth",
  ORIGIN: "https://tsunami.example",
  TSDHN_PREVIEW: undefined,
  GOOGLE_CLIENT_ID: "google-id",
  GOOGLE_CLIENT_SECRET: "google-secret",
  GITHUB_CLIENT_ID: "github-id",
  GITHUB_CLIENT_SECRET: undefined,
}));
vi.mock("#lib/server/mailer.js", () => ({ sendMail: vi.fn() }));
vi.mock("$app/server", () => ({ getRequestEvent: vi.fn() }));
vi.mock("#lib/server/db/index.js", () => ({ db: {} }));

const { auth, socialProviders } = await import("./auth");

/** An in-memory store of one user's sign-in accounts and sessions. */
function fakeAdapter(emailVerified: boolean | null, providers: string[]) {
  const state = {
    accounts: providers.map((providerId, index) => ({ id: `a${index}`, providerId })),
    sessions: 2,
  };
  const adapter = {
    findUserById: () => Promise.resolve(emailVerified === null ? null : { emailVerified }),
    findAccounts: () => Promise.resolve(state.accounts),
    deleteAccount: (id: string) => {
      state.accounts = state.accounts.filter((account) => account.id !== id);
      return Promise.resolve();
    },
    deleteUserSessions: () => {
      state.sessions = 0;
      return Promise.resolve();
    },
  };
  return { adapter, state };
}

describe("a provider account joining a user", () => {
  const cases = [
    {
      name: "removes the password and sessions of an unverified user",
      verified: false,
      existing: ["credential"],
      joining: "github",
      left: [],
      sessions: 0,
    },
    {
      name: "keeps the password of a verified user",
      verified: true,
      existing: ["credential"],
      joining: "github",
      left: ["credential"],
      sessions: 2,
    },
    {
      name: "keeps other providers and sessions when there is no password",
      verified: false,
      existing: ["google"],
      joining: "github",
      left: ["google"],
      sessions: 2,
    },
    {
      name: "leaves a password sign-up alone",
      verified: false,
      existing: [],
      joining: "credential",
      left: [],
      sessions: 2,
    },
    {
      name: "does nothing for a missing user",
      verified: null,
      existing: ["credential"],
      joining: "github",
      left: ["credential"],
      sessions: 2,
    },
  ];

  it.each(cases)("$name", async ({ verified, existing, joining, left, sessions }) => {
    const { adapter, state } = fakeAdapter(verified, existing);
    const before = auth.options.databaseHooks?.account?.create?.before;
    await before?.(
      { providerId: joining, userId: "u1" } as never,
      { context: { internalAdapter: adapter } } as never,
    );
    expect(state.accounts.map((account) => account.providerId)).toEqual(left);
    expect(state.sessions).toBe(sessions);
  });
});

describe("social sign-in configuration", () => {
  it("offers only the providers whose client id and secret are both set", () => {
    expect(socialProviders).toEqual(["google"]);
    expect(Object.keys(auth.options.socialProviders ?? {})).toEqual(["google"]);
  });
});
