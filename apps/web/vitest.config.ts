import { defineConfig } from "vitest/config";

export default defineConfig({
  test: {
    environment: "node",
    include: ["src/**/*.test.ts"],
    // Starting workerd for a D1 and the preview server take ~2s idle and over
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
        // serve.test.ts runs these in the preview server's own process.
        "src/lib/server/db/index.ts",
        "src/lib/server/preview/database.ts",
        "src/hooks.server.ts",
      ],
    },
  },
});
