import type { Environment } from "vitest/runtime";

// Node globals, with modules transformed for the client: the Svelte plugin compiles runes to
// their client form only there, and the server form never runs an effect.
export default {
  name: "runes",
  viteEnvironment: "client",
  setup: () => ({ teardown: () => {} }),
} satisfies Environment;
