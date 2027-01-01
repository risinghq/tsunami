import { bindings, defineConfig } from "cf/config";

// The adapter supplies the entrypoint and the assets binding.
export default defineConfig(({ mode }) => ({
  worker: {
    name: "tsunami",
    domains: ["tsunami.rising.sh"],
    workersDev: false,
    compatibilityDate: "2026-10-01",
    observability: {
      enabled: true,
      redactQueryString: true,
      logs: { enabled: true, invocationLogs: false },
      issues: { enabled: true },
    },
    env: {
      DB: bindings.d1({ name: "tsunami", id: "1d4fde90-7e5a-4627-96de-f52e59bbdc50" }),
      // Quake grids and simulation outputs.
      FILES: bindings.r2({ name: "tsdhn-results" }),
      EMAIL: bindings.sendEmail({ allowedSenderAddresses: ["no-reply@rising.sh"] }),
      // A namespace id is account-wide: another Worker that reused it would share the count.
      ESTIMATE_LIMIT: bindings.rateLimit({
        namespace: "7103",
        simple: { limit: 60, period: 60 },
      }),
      // A declared secret blocks the deploy until it is set, so the optional
      // sign-in providers and ADMIN_EMAILS stay undeclared.
      BETTER_AUTH_SECRET: bindings.secret(),
      COMPUTE_API_TOKEN: bindings.secret(),
      // Development takes these from its environment, so a local worker needs no release.
      ...(mode === "production" && {
        ORIGIN: bindings.text("https://tsunami.rising.sh"),
        REQUIRE_RELEASE: bindings.text("1"),
      }),
    },
  },
}));
