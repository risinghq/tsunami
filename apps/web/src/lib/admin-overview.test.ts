import { describe, expect, it } from "vitest";

import { formatSeconds, modelLabel, runDetail, runTime, shortId } from "./admin-overview.js";

describe("admin overview formatting", () => {
  const now = new Date("2026-12-07T12:00:00Z");

  it("says how long a job ran, or has run so far, and nothing before it starts", () => {
    expect(runTime("2026-12-07T11:57:00Z", "2026-12-07T11:59:30Z", now)).toBe("duró 3 min");
    expect(runTime("2026-12-07T10:55:00Z", null, now)).toBe("lleva 1 h 5 min");
    expect(runTime(null, null, now)).toBeNull();
  });

  it("sums up a run with only the parts it has", () => {
    const waiting = {
      status: "queued",
      step: null,
      worker_names: [],
      started_at: null,
      finished_at: null,
      verdict: null,
    };
    expect(runDetail(waiting, now)).toBe("");

    const started = {
      ...waiting,
      worker_names: ["zeus", "hera"],
      started_at: "2026-12-07T11:57:00Z",
    };
    expect(runDetail({ ...started, status: "running" }, now)).toMatch(
      /^[^·]+ · en zeus, hera · lleva 3 min$/u,
    );

    const checked = { ...started, status: "completed", finished_at: "2026-12-07T11:59:00Z" };
    expect(runDetail({ ...checked, verdict: "mismatch" }, now)).toBe(
      "en zeus, hera · duró 2 min · No coincide",
    );
  });

  it("gives seconds under a minute and minutes after", () => {
    expect(formatSeconds(42.4)).toBe("42 s");
    expect(formatSeconds(125)).toBe("2 min");
  });

  it("names the models as the new-simulation form does, and keeps an unknown one", () => {
    expect(modelLabel("forecast")).toBe("Pronóstico");
    expect(modelLabel("legacy")).toBe("DHN");
    expect(modelLabel("other")).toBe("other");
  });

  it("shortens an id to its last 8 characters", () => {
    expect(shortId("00000000-0000-4000-8000-000000000001")).toBe("00000001");
  });
});
