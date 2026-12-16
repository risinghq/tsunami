import { defineConfig } from "vitest/config";

export default defineConfig({
  test: {
    environment: "node",
    include: ["src/**/*.test.ts"],
    // Starting workerd for a D1 takes ~2s idle and over
    // 15s while `mise run check` runs every suite at once.
    hookTimeout: 60_000,
    testTimeout: 60_000,
    // Its server entry imports `$app/server`, which only a test's mock provides.
    server: { deps: { inline: ["sveltekit-superforms"] } },
    coverage: {
      provider: "v8",
      reporter: ["text", "lcov"],
      include: ["src/**/*.ts"],
      exclude: [
        "src/**/*.test.ts",
        "src/lib/server/db/auth.schema.ts",
        // Only a running Worker loads these; tests open their own D1 through test/d1.ts.
        "src/lib/server/db/index.ts",
        "src/lib/server/preview/database.ts",
        "src/hooks.server.ts",
      ],
    },
  },
});
