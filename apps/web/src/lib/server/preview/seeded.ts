import type { EarthquakeInput } from "#lib/schema/earthquake.js";
import { type JobKind, kindsOf } from "#lib/schema/job.js";
import type { Model } from "#lib/schema/model.js";
import type { Visibility } from "#lib/schema/visibility.js";
import type { NewJob, NewSimulation } from "#lib/server/db/schema.js";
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
import { PREVIEW_WORKER_ID } from "./job-history.js";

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
  /** Who besides the demo user can open it; private by default. */
  visibility?: Visibility;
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
    job: { status: "failed", error: "Simulation failed at step 'propagation' (MemoryError)" },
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
      flood: { coast: "callao", terrain: "deltadtm", datum: "mhw" },
    },
    model: "forecast",
    job: { status: "completed", minutes: 85 },
    visibility: "public",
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
  jobs: NewJob[];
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

/** One job's state; `stepIndex` counts that job's own steps from 1. */
type JobState =
  | { status: "queued" }
  | { status: "running"; stepIndex: number }
  | { status: "completed"; minutes: number }
  | { status: "failed"; stepIndex: number; error: string | null; minutes: number };

const FAILED_STEP = 3;
const FAILED_MINUTES = 20;
const FLOOD_FRACTION = 0.42;

/** A run's rows as the worker protocol leaves them in each state, with its uploaded files. */
export function seededRun({ id, userId, input, model, createdAt, job: state }: RunSeed): SeededRun {
  const after = (minutes: number) => new Date(createdAt.getTime() + minutes * MINUTE);
  const jobs = kindsOf(input).map((kind) =>
    seededJob(id, kind, stepsFor(model, kind), createdAt, jobState(state, kind, model)),
  );
  const queued: NewSimulation = { id, userId, params: input, model, createdAt };
  if (state.status === "queued") return { row: queued, jobs, objects: [] };

  const started = {
    ...queued,
    status: state.status,
    calculation: calculationFor(input),
    travelTimes: travelTimesFor(input),
    startedAt: after(1),
  };
  switch (state.status) {
    case "running":
      return { row: started, jobs, objects: [] };
    case "failed":
      return {
        row: { ...started, error: state.error, finishedAt: after(FAILED_MINUTES) },
        jobs,
        objects: [],
      };
    case "completed":
      return {
        row: {
          ...started,
          outputs: Object.keys(filesFor(model, input)),
          documents: documentsFor(model, input),
          finishedAt: after(state.minutes),
        },
        jobs,
        objects: objectFiles(model, input).map(({ spec, file }) => ({
          name: spec.name,
          key: outputKey(id, spec),
          file,
        })),
      };
  }
}

/**
 * The state of one job of a run in `state`. A running run's `stepIndex` counts the wave's steps
 * and then the flood's, so a flood runs once the wave is done. A failed run's wave fails, and its
 * flood stops.
 */
function jobState(state: SeededState, kind: JobKind, model: Model): JobState {
  const waveSteps = stepsFor(model, "wave").length;
  switch (state.status) {
    case "queued":
    case "completed":
      return state;
    case "running":
      if (kind === "wave") {
        return state.stepIndex > waveSteps
          ? { status: "completed", minutes: waveSteps }
          : { status: "running", stepIndex: state.stepIndex };
      }
      return state.stepIndex > waveSteps
        ? { status: "running", stepIndex: state.stepIndex - waveSteps }
        : { status: "queued" };
    case "failed":
      return kind === "wave"
        ? { status: "failed", stepIndex: FAILED_STEP, error: state.error, minutes: FAILED_MINUTES }
        : { status: "failed", stepIndex: 0, error: null, minutes: FAILED_MINUTES };
  }
}

/** The wave job takes the run's id; the flood job's id is fixed so a preview link stays good. */
function seededJob(
  simulationId: string,
  kind: JobKind,
  steps: readonly string[],
  createdAt: Date,
  state: JobState,
): NewJob {
  const id = kind === "wave" ? simulationId : `0000f00d${simulationId.slice(8)}`;
  const after = (minutes: number) => new Date(createdAt.getTime() + minutes * MINUTE);
  const base: NewJob = { id, simulationId, kind, createdAt };
  if (state.status === "queued") return { ...base, availableAt: createdAt };

  const at = (stepIndex: number) =>
    stepIndex > 0 ? { step: steps[stepIndex - 1], stepIndex } : { step: null, stepIndex: null };
  const started = {
    ...base,
    status: state.status,
    attempt: 1,
    workerId: PREVIEW_WORKER_ID,
    totalSteps: steps.length,
    startedAt: after(1),
  };
  switch (state.status) {
    case "running":
      return {
        ...started,
        ...at(state.stepIndex),
        stepFraction: kind === "flood" ? FLOOD_FRACTION : null,
      };
    case "failed":
      return {
        ...started,
        ...at(state.stepIndex),
        attempt: state.stepIndex > 0 ? 2 : 1,
        error: state.error,
        finishedAt: after(state.minutes),
      };
    case "completed":
      return { ...started, ...at(steps.length), finishedAt: after(state.minutes) };
  }
}

/** The demo user's simulations, dated back from `now`. */
export function seededSimulations(now: number): SeededRun[] {
  return SEEDED.map(({ id, ago, input, model = "legacy", job, visibility = "private" }) => {
    const run = seededRun({
      id,
      userId: DEMO_USER.id,
      input: { ...input, origin: new Date(now - (ago + 5) * MINUTE).toISOString() },
      model,
      createdAt: new Date(now - ago * MINUTE),
      job,
    });
    return { ...run, row: { ...run.row, visibility } };
  });
}
