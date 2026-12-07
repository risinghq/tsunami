import { defineConfig } from "vitest/config";

export default defineConfig({
  test: {
    environment: "node",
    include: ["src/**/*.test.ts"],
    // PGlite's WASM boot and a spawned preview server take ~2s idle and over
    // 15s while `mise run check` runs every suite at once.
    hookTimeout: 60_000,
    testTimeout: 60_000,
    coverage: {
      provider: "v8",
      reporter: ["text", "lcov"],
      include: ["src/**/*.ts"],
      exclude: [
        "src/**/*.test.ts",
        "src/lib/server/db/auth.schema.ts",
        // Database-backed routes are covered by integration tests.
        "src/lib/server/db/index.ts",
        "src/hooks.server.ts",
        "src/lib/server/simulation-repository.ts",
      ],
    },
  },
});
