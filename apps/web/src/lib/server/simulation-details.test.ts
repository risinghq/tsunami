import type { Job } from "@tsdhn/api-client";
import { describe, expect, it } from "vitest";

import type { Simulation } from "./db/schema";
import { toSimulationDetails } from "./simulation-details";

const SIMULATION: Simulation = {
  id: "00000000-0000-4000-8000-000000000001",
  userId: "user-1",
  params: { Mw: 8.0, h: 25, lat0: -12.1, lon0: -77.2, origin: "2026-10-09T09:30:00Z" },
  model: "forecast",
  createdAt: new Date("2026-01-01T00:00:00Z"),
  submissionError: null,
};

const STALE = { ...SIMULATION, submissionError: "stale submission error" };

const job = (values: Partial<Job>): Job => ({
  simulation_id: SIMULATION.id,
  status: "running",
  outputs: [],
  ...values,
});

describe("toSimulationDetails", () => {
  it("reports submitting before a job exists", () => {
    expect(toSimulationDetails(SIMULATION, undefined)).toMatchObject({
      status: "submitting",
      error: null,
      outputs: [],
    });
  });

  it("reports a submission that failed before a job exists", () => {
    const simulation = { ...SIMULATION, submissionError: "compute service unreachable" };

    expect(toSimulationDetails(simulation, undefined)).toMatchObject({
      status: "submission_failed",
      error: "compute service unreachable",
    });
  });

  it("prefers the job's status and error over an earlier submission error", () => {
    const failed = job({ status: "failed", error: "worker crashed" });

    expect(toSimulationDetails(STALE, failed)).toMatchObject({
      status: "failed",
      error: "worker crashed",
    });
  });

  it("reads the job's times as dates", () => {
    const expired = job({
      status: "completed",
      started_at: "2026-01-01T00:01:00Z",
      outputs_expired_at: "2026-10-01T00:00:00Z",
    });

    expect(toSimulationDetails(SIMULATION, expired)).toMatchObject({
      startedAt: new Date("2026-01-01T00:01:00Z"),
      finishedAt: null,
      outputsExpiredAt: new Date("2026-10-01T00:00:00Z"),
    });
  });
});
