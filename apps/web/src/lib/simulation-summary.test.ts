import { describe, expect, it } from "vitest";

import { calculationFor } from "#lib/server/preview/canned.js";
import type { SimulationDetails } from "#lib/server/simulation-details.js";
import type { JobProgress } from "#lib/simulation-status.js";

import { summarize } from "./simulation-summary";

function wave(overrides: Partial<JobProgress>): JobProgress {
  return {
    kind: "wave",
    status: "queued",
    step: null,
    stepIndex: null,
    totalSteps: null,
    stepFraction: null,
    ...overrides,
  };
}

function sim(overrides: Partial<SimulationDetails>): SimulationDetails {
  return {
    id: "sim-1",
    params: { Mw: 8.4, h: 25, lat0: -17.6, lon0: -71.9, origin: "2026-10-09T21:05:00Z" },
    model: "legacy",
    createdAt: new Date("2026-10-09T21:05:00Z"),
    status: "completed",
    details: null,
    jobs: [wave({ status: "completed" })],
    calculation: null,
    travelTimes: { arrival_times: { Arica: "2026-10-10T00:19:00Z" }, distances: {} },
    error: null,
    outputs: [],
    startedAt: null,
    finishedAt: null,
    outputsExpiredAt: null,
    visibility: "private",
    ...overrides,
  };
}

describe("simulation summary", () => {
  it("keeps the verdict and drops the travel-time tables", () => {
    const params = { Mw: 8.4, h: 25, lat0: -17.6, lon0: -71.9, origin: "2026-10-09T21:05:00Z" };
    const calculation = { ...calculationFor(params), tsunami_warning: "Genera un tsunami pequeño" };
    const summary = summarize(sim({ calculation }));

    expect(summary).toEqual({
      id: "sim-1",
      createdAt: new Date("2026-10-09T21:05:00Z"),
      status: "completed",
      magnitude: 8.4,
      latitude: -17.6,
      longitude: -71.9,
      warning: "Genera un tsunami pequeño",
      progress: null,
    });
  });

  it("reports progress only while the simulation moves", () => {
    const running = summarize(
      sim({
        status: "running",
        jobs: [wave({ status: "running", step: "uplift", stepIndex: 2, totalSteps: 8 })],
      }),
    );

    expect(running.progress).toMatchObject({
      label: "Deformación del fondo marino",
      position: "2 de 8",
    });
    expect(summarize(sim({ status: "failed" })).progress).toBeNull();
  });
});
