import { expect, it, vi } from "vitest";

const state = vi.hoisted(() => ({ session: true, shownSession: true, path: "/simulations" }));

vi.mock("#lib/auth-client.js", () => ({
  authClient: {
    signOut: async () => {
      state.session = false;
    },
  },
}));
vi.mock("$app/navigation", () => ({
  refreshAll: async () => {
    state.shownSession = state.session;
  },
  goto: async (path: string) => {
    state.path = path;
  },
}));

import { signOut } from "./sign-out";

it("leaves the reader on the public home with no trace of the account", async () => {
  await signOut();
  expect(state).toEqual({ session: false, shownSession: false, path: "/" });
});
