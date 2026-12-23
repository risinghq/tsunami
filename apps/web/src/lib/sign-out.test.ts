import { expect, it, vi } from "vitest";

import { signOut } from "./sign-out";

const state = vi.hoisted(() => ({ session: true, shownSession: true, path: "/simulations" }));

vi.mock("#lib/auth-client.js", () => ({
  authClient: {
    signOut: () => {
      state.session = false;
      return Promise.resolve();
    },
  },
}));
vi.mock("$app/navigation", () => ({
  refreshAll: () => {
    state.shownSession = state.session;
    return Promise.resolve();
  },
  goto: (path: string) => {
    state.path = path;
    return Promise.resolve();
  },
}));

it("leaves the reader on the public home with no trace of the account", async () => {
  await signOut();
  expect(state).toEqual({ session: false, shownSession: false, path: "/" });
});
