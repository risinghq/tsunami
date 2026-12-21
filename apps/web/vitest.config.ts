import { svelte } from "@sveltejs/vite-plugin-svelte";
import { defineConfig } from "vitest/config";

export default defineConfig({
  test: {
    environment: "node",
    // Rune modules need the Svelte plugin and the client build of Svelte, where effects run; the
    // server suites keep Node's resolution.
    projects: [
      {
        extends: true,
        test: {
          name: "server",
          include: ["src/**/*.test.ts"],
          exclude: ["src/**/*.svelte.test.ts"],
        },
      },
      {
        extends: true,
        plugins: [svelte()],
        // Node would pick the server build of `svelte`, whose `flushSync` does nothing.
        resolve: { conditions: ["browser", "module", "development|production"] },
        test: {
          name: "runes",
          include: ["src/**/*.svelte.test.ts"],
          environment: "./test/runes-environment.ts",
          server: { deps: { inline: ["svelte"] } },
        },
      },
    ],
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
        // It reads the model's assets through `$app/server`; tests call estimate.ts.
        "src/lib/server/estimate/index.ts",
        "src/hooks.server.ts",
      ],
    },
  },
});
