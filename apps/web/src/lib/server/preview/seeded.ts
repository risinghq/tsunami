import type { EarthquakeInput } from "#lib/schema/earthquake.js";
import type { Model } from "#lib/schema/model.js";
import type { NewSimulation } from "#lib/server/db/schema.js";
import { outputKey } from "#lib/server/jobs/output-specs.js";

import {
  calculationFor,
  type CannedFile,
  DEMO_USER,
  documentsFor,
  filesFor,
  objectFiles,
  stepsFor,
  travelTimesFor,
} from "./canned.js";

const MINUTE = 60_000;

export type SeededState =
  | { status: "completed"; minutes: number }
  | { status: "running"; stepIndex: number }
  | { status: "queued" }
  | { status: "failed"; error: string };

interface Seeded {
  id: string;
  /** Minutes before now that the user submitted it. */
  ago: number;
  input: Omit<EarthquakeInput, "origin">;
  model?: Model;
  job: SeededState;
}

const SEEDED: Seeded[] = [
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
    job: { status: "failed", error: "Simulation failed at step 'tsunami' (RuntimeError)" },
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
  {
    id: "00000000-0000-4000-8000-000000000008",
    ago: 130,
    input: {
      Mw: 8.9,
      h: 20,
      lat0: -12.3,
      lon0: -77.9,
      flood: { coast: "callao", terrain: "deltadtm" },
    },
    model: "forecast",
    job: { status: "completed", minutes: 85 },
  },
  {
    id: "00000000-0000-4000-8000-000000000009",
    ago: 35,
    input: {
      Mw: 8.8,
      h: 20,
      lat0: -9.6,
      lon0: -79.6,
      flood: { coast: "chimbote", terrain: "glo30" },
    },
    model: "forecast",
    job: { status: "running", stepIndex: 2 },
  },
];

/** A file a finished preview run keeps in R2. */
export interface SeededObject {
  /** The output's name in the run's `outputs`. */
  name: string;
  key: string;
  file: CannedFile;
}

export interface SeededRun {
  row: NewSimulation;
  objects: SeededObject[];
}

interface RunSeed {
  id: string;
  userId: string | null;
  input: EarthquakeInput;
  model: Model;
  createdAt: Date;
  job: SeededState;
}

/** A run's row as the worker protocol leaves it in each state, with its uploaded files. */
export function seededRun({ id, userId, input, model, createdAt, job }: RunSeed): SeededRun {
  const queued: NewSimulation = {
    id,
    userId,
    params: input,
    model,
    createdAt,
    availableAt: createdAt,
  };
  if (job.status === "queued") return { row: queued, objects: [] };

  const steps = stepsFor(model, input);
  const after = (minutes: number) => new Date(createdAt.getTime() + minutes * MINUTE);
  const at = (stepIndex: number) => ({ step: steps[stepIndex - 1], stepIndex });
  const started = {
    ...queued,
    status: job.status,
    availableAt: null,
    attempt: 1,
    totalSteps: steps.length,
    calculation: calculationFor(input),
    travelTimes: travelTimesFor(input),
    startedAt: after(1),
  };
  switch (job.status) {
    case "running":
      return { row: { ...started, ...at(job.stepIndex) }, objects: [] };
    case "failed":
      return {
        row: { ...started, ...at(3), error: job.error, finishedAt: after(20) },
        objects: [],
      };
    case "completed":
      return {
        row: {
          ...started,
          ...at(steps.length),
          outputs: Object.keys(filesFor(model, input)),
          documents: documentsFor(model, input),
          finishedAt: after(job.minutes),
        },
        objects: objectFiles(model, input).map(({ spec, file }) => ({
          name: spec.name,
          key: outputKey(id, spec),
          file,
        })),
      };
  }
}

/** The demo user's simulations, dated back from `now`. */
export function seededSimulations(now: number): SeededRun[] {
  return SEEDED.map(({ id, ago, input, model = "legacy", job }) =>
    seededRun({
      id,
      userId: DEMO_USER.id,
      input: { ...input, origin: new Date(now - (ago + 5) * MINUTE).toISOString() },
      model,
      createdAt: new Date(now - ago * MINUTE),
      job,
    }),
  );
}
