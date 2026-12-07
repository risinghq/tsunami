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
vi.mock("$app/server", () => ({ getRequestEvent: vi.fn() }));
vi.mock("#lib/server/db/index.js", () => ({ db: {} }));

const { auth, socialProviders } = await import("./auth");

describe("social sign-in configuration", () => {
  it("offers only the providers whose client id and secret are both set", () => {
    expect(socialProviders).toEqual(["google"]);
    expect(Object.keys(auth.options.socialProviders ?? {})).toEqual(["google"]);
  });
});
