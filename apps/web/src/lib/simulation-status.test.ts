import { describe, expect, it } from "vitest";

import { isFinished, isInFlight, milestonesOf, progressOf, statusMeta } from "./simulation-status";

const job = {
  status: "running",
  step: null,
  stepIndex: null,
  totalSteps: null,
  stepFraction: null,
};

describe("simulation status", () => {
  it("separates states that are watched from settled ones", () => {
    expect(isInFlight("running")).toBe(true);
    expect(isInFlight("failed")).toBe(false);
    expect(isFinished("completed")).toBe(true);
    expect(isFinished("queued")).toBe(false);
  });

  it("keeps an unknown status readable", () => {
    expect(statusMeta("paused")).toEqual({ label: "paused", tone: "neutral" });
  });
});

describe("milestones", () => {
  const states = (input: Parameters<typeof milestonesOf>[0]) =>
    milestonesOf(input).map((m) => m.state);
  const wave = (status: string, step: string | null = null) => ({
    ...job,
    kind: "wave" as const,
    status,
    step,
  });
  const start = {
    status: "queued",
    jobs: [wave("queued")],
    hasSource: false,
    hasArrivals: false,
  };

  it.each([
    [
      "a queued run waits on the first",
      start,
      ["current", "pending", "pending", "pending", "pending"],
    ],
    [
      "a running run with its source works on arrivals",
      { ...start, status: "running", jobs: [wave("running")], hasSource: true },
      ["done", "done", "current", "pending", "pending"],
    ],
    [
      "a map step means the wave has crossed",
      {
        status: "running",
        jobs: [wave("running", "max_height_map")],
        hasSource: true,
        hasArrivals: true,
      },
      ["done", "done", "done", "done", "current"],
    ],
    [
      "a completed run has every milestone",
      { status: "completed", jobs: [wave("completed")], hasSource: true, hasArrivals: true },
      ["done", "done", "done", "done", "done"],
    ],
  ])("%s", (_name, input, expected) => {
    expect(states(input)).toEqual(expected);
  });

  it("ends a coast's run on its flood job", () => {
    const flood = { ...job, kind: "flood" as const, step: "inundation", stepFraction: 0.42 };
    const run = { status: "running", hasSource: true, hasArrivals: true };
    const milestones = milestonesOf({ ...run, jobs: [wave("completed"), flood] });
    expect(milestones.at(-1)).toEqual({
      label: "Inundación de la costa",
      state: "current",
      percent: 42,
    });
    expect(milestones.slice(0, -1).map((m) => m.percent)).toEqual([null, null, null, null]);
  });
});

describe("progress", () => {
  it("names the step instead of the pipeline identifier", () => {
    const progress = progressOf({ ...job, step: "propagation", stepIndex: 3, totalSteps: 8 });

    expect(progress.label).toBe("Propagación del tsunami");
    expect(progress.position).toBe("3 de 8");
    expect(progress.percent).toBe(31);
  });

  it("shows movement during the first step", () => {
    const progress = progressOf({ ...job, step: "fault_plane", stepIndex: 1, totalSteps: 8 });

    expect(progress.percent).toBeGreaterThan(0);
  });

  it("follows a step that reports its share", () => {
    const at = (stepFraction: number) =>
      progressOf({ ...job, step: "inundation", stepIndex: 2, totalSteps: 2, stepFraction }).percent;

    expect([at(0), at(0.5), at(1)]).toEqual([50, 75, 100]);
  });

  it("explains waiting without a percentage", () => {
    expect(progressOf({ ...job, status: "queued" })).toMatchObject({ percent: null });
    expect(progressOf(job).label).toBe("Preparando el cálculo");
  });
});
