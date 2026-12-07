import { describe, expect, it } from "vitest";

import { configuredProviders } from "./social-providers.js";

describe("configuredProviders", () => {
  it("keeps a provider only when both its id and secret are set", () => {
    const result = configuredProviders({
      google: { clientId: "g-id", clientSecret: "g-secret" },
      github: { clientId: "gh-id", clientSecret: "" },
    });

    expect(result).toEqual({
      config: { google: { clientId: "g-id", clientSecret: "g-secret" } },
      names: ["google"],
    });
  });

  it("offers nothing when no credentials are set", () => {
    expect(configuredProviders({ google: {}, github: {} })).toEqual({ config: {}, names: [] });
  });

  it("lists Google before GitHub, as the pages show them", () => {
    const result = configuredProviders({
      github: { clientId: "c", clientSecret: "d" },
      google: { clientId: "a", clientSecret: "b" },
    });

    expect(result.names).toEqual(["google", "github"]);
  });
});
