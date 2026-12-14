import type { EarthquakeInput } from "#lib/schema/earthquake.js";
import type { Model } from "#lib/schema/model.js";
import type { NewSimulation } from "#lib/server/db/schema.js";

import {
  calculationFor,
  DEMO_USER,
  documentsFor,
  STEPS,
  storedOutputs,
  travelTimesFor,
} from "./canned.js";
import { type ComputeJob, queuedJob } from "./compute-job.js";

const MINUTE = 60_000;

interface Seeded {
  id: string;
  /** Minutes before now that the user submitted it. */
  ago: number;
  input: Omit<EarthquakeInput, "origin">;
  model?: Model;
  job:
    | { status: "completed"; minutes: number }
    | { status: "running"; stepIndex: number }
    | { status: "queued" }
    | { status: "failed"; error: string }
    | { status: "submission_failed"; error: string };
}

export const SEEDED: Seeded[] = [
  {
    id: "00000000-0000-4000-8000-000000000001",
    ago: 180,
    input: { Mw: 8.4, h: 15, lat0: -19.6, lon0: -71.2 },
    job: { status: "completed", minutes: 62 },
  },
  {
    id: "00000000-0000-4000-8000-000000000002",
    ago: 25,
    input: { Mw: 8.1, h: 20, lat0: -12.5, lon0: -78.4 },
    job: { status: "running", stepIndex: 3 },
  },
  {
    id: "00000000-0000-4000-8000-000000000003",
    ago: 2,
    input: { Mw: 7.6, h: 30, lat0: -15.8, lon0: -75.9 },
    job: { status: "queued" },
  },
  {
    id: "00000000-0000-4000-8000-000000000004",
    ago: 1500,
    input: { Mw: 8, h: 25, lat0: -33.2, lon0: -72.4 },
    job: {
      status: "failed",
      error:
        'Traceback (most recent call last):\n  File "tsdhn/engine.py", line 131, in run\n    step.run(context)\nRuntimeError: tsunami step exited with status 1 (preview failure)',
    },
  },
  {
    id: "00000000-0000-4000-8000-000000000005",
    ago: 10,
    input: { Mw: 7.4, h: 35, lat0: -5.9, lon0: -81.5 },
    job: {
      status: "submission_failed",
      error: "connect ECONNREFUSED 127.0.0.1:8000 (preview failure)",
    },
  },
  {
    id: "00000000-0000-4000-8000-000000000006",
    ago: 4300,
    input: { Mw: 7.8, h: 10, lat0: -10.1, lon0: -79.6 },
    job: { status: "completed", minutes: 48 },
  },
  {
    id: "00000000-0000-4000-8000-000000000007",
    ago: 40,
    input: { Mw: 8.6, h: 20, lat0: -13.4, lon0: -77.8 },
    model: "forecast",
    job: { status: "completed", minutes: 4 },
  },
];

const createdAtOf = ({ ago }: Seeded, now: number) => new Date(now - ago * MINUTE);

const inputOf = ({ ago, input }: Seeded, now: number): EarthquakeInput => ({
  ...input,
  origin: new Date(now - (ago + 5) * MINUTE).toISOString(),
});

/** The demo user's simulations, as the web app stores them. */
export function seededSimulations(now: number): NewSimulation[] {
  return SEEDED.map((seeded) => ({
    id: seeded.id,
    userId: DEMO_USER.id,
    params: inputOf(seeded, now),
    model: seeded.model ?? "legacy",
    createdAt: createdAtOf(seeded, now),
    submissionError: seeded.job.status === "submission_failed" ? seeded.job.error : null,
  }));
}

/** The compute service's jobs for those simulations. One whose submission failed has none. */
export function seededJobs(now: number): ComputeJob[] {
  return SEEDED.flatMap((seeded) => {
    const { id, model = "legacy", job } = seeded;
    if (job.status === "submission_failed") return [];
    const queued = queuedJob({
      simulationId: id,
      input: inputOf(seeded, now),
      model,
      createdAt: createdAtOf(seeded, now),
    });
    return [{ ...queued, ...progressOf(job, queued) }];
  });
}

function progressOf(
  job: Exclude<Seeded["job"], { status: "submission_failed" }>,
  { input, model, createdAt }: ComputeJob,
): Partial<ComputeJob> {
  if (job.status === "queued") return {};
  const steps = STEPS[model];
  const after = (minutes: number) => new Date(createdAt.getTime() + minutes * MINUTE);
  const at = (stepIndex: number) => ({ step: steps[stepIndex - 1], stepIndex });
  const started = {
    status: job.status,
    totalSteps: steps.length,
    calculation: calculationFor(input),
    travelTimes: travelTimesFor(input),
    startedAt: after(1),
  };
  switch (job.status) {
    case "running":
      return { ...started, ...at(job.stepIndex) };
    case "failed":
      return { ...started, ...at(3), error: job.error, finishedAt: after(20) };
    case "completed":
      return {
        ...started,
        ...at(steps.length),
        outputs: storedOutputs(model, input),
        documents: documentsFor(model, input),
        finishedAt: after(job.minutes),
      };
  }
}
