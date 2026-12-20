import { describe, expect, it } from "vitest";

import type { Simulation } from "./db/schema";
import { toSimulationDetails } from "./simulation-details";

const STARTED = new Date("2026-01-01T00:00:00Z");
const DAY_MS = 86_400_000;

const ROW: Simulation = {
  id: "00000000-0000-4000-8000-000000000001",
  userId: "user-1",
  params: { Mw: 8.0, h: 25, lat0: -12.1, lon0: -77.2, origin: "2026-10-09T09:30:00Z" },
  model: "forecast",
  status: "running",
  details: null,
  step: "simulate",
  stepIndex: 2,
  totalSteps: 5,
  stepFraction: null,
  calculation: null,
  travelTimes: null,
  outputs: [],
  documents: { station_records: [] },
  error: null,
  attempt: 1,
  availableAt: null,
  leaseToken: "secret-lease",
  leaseExpiresAt: new Date("2026-01-01T00:02:00Z"),
  workerId: "worker-1",
  checkOf: null,
  verdict: "match",
  createdAt: new Date("2025-12-31T23:59:00Z"),
  startedAt: STARTED,
  finishedAt: null,
};

describe("toSimulationDetails", () => {
  it("never shows the user the lease, the worker, its check or the owner", () => {
    const details = toSimulationDetails(ROW, STARTED);

    for (const hidden of [
      "userId",
      "documents",
      "attempt",
      "availableAt",
      "leaseToken",
      "leaseExpiresAt",
      "workerId",
      "checkOf",
      "verdict",
    ]) {
      expect(details, hidden).not.toHaveProperty(hidden);
    }
    expect(details).toMatchObject({
      id: ROW.id,
      status: "running",
      step: "simulate",
      stepIndex: 2,
    });
  });

  it.each([
    { name: "a run that never started", startedAt: null, days: 400, expired: null },
    { name: "a run inside the 90 days", startedAt: STARTED, days: 89, expired: null },
    { name: "a run at 90 days", startedAt: STARTED, days: 90, expired: 90 },
    { name: "a run long past 90 days", startedAt: STARTED, days: 200, expired: 90 },
  ])("dates the deleted files of $name", ({ startedAt, days, expired }) => {
    const now = new Date(STARTED.getTime() + days * DAY_MS);
    const details = toSimulationDetails({ ...ROW, startedAt }, now);

    expect(details.outputsExpiredAt).toEqual(
      expired === null ? null : new Date(STARTED.getTime() + expired * DAY_MS),
    );
  });
});
