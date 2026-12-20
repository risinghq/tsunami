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
  const start = {
    status: "queued",
    step: null,
    hasSource: false,
    hasArrivals: false,
    floods: false,
  };

  it.each([
    [
      "a queued job waits on the first",
      start,
      ["current", "pending", "pending", "pending", "pending"],
    ],
    [
      "a running job with its source works on arrivals",
      { ...start, status: "running", hasSource: true },
      ["done", "done", "current", "pending", "pending"],
    ],
    [
      "a map step means the wave has crossed",
      { ...start, status: "running", step: "max_height_map", hasSource: true, hasArrivals: true },
      ["done", "done", "done", "done", "current"],
    ],
    [
      "a completed job has every milestone",
      { ...start, status: "completed", hasSource: true, hasArrivals: true },
      ["done", "done", "done", "done", "done"],
    ],
  ])("%s", (_name, input, expected) => {
    expect(states(input)).toEqual(expected);
  });

  it("ends a coast's run on its flood", () => {
    const flooding = { ...start, status: "running", step: "inundation", floods: true };
    expect(milestonesOf({ ...flooding, hasSource: true, hasArrivals: true }).at(-1)).toEqual({
      label: "Inundación de la costa",
      state: "current",
    });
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
