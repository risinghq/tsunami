import type { Calculation, Job, TravelTimes } from "@tsdhn/api-client";

import type { ForecastDocuments } from "#lib/forecast.js";
import type { EarthquakeInput } from "#lib/schema/earthquake.js";
import type { Model } from "#lib/schema/model.js";

export type StoredOutput = {
  name: string;
  /** Absent for an output the job row keeps in `calculation`, `travel_times` or `documents`. */
  key?: string;
  filename: string;
  content_type: string;
};

export interface ComputeJob {
  simulationId: string;
  input: EarthquakeInput;
  model: Model;
  createdAt: Date;
  status: "queued" | "running" | "completed" | "failed";
  step: string | null;
  stepIndex: number | null;
  totalSteps: number | null;
  calculation: Calculation | null;
  travelTimes: TravelTimes | null;
  outputs: StoredOutput[];
  documents: ForecastDocuments;
  error: string | null;
  startedAt: Date | null;
  finishedAt: Date | null;
}

export function queuedJob(
  submission: Pick<ComputeJob, "simulationId" | "input" | "model" | "createdAt">,
): ComputeJob {
  return {
    ...submission,
    status: "queued",
    step: null,
    stepIndex: null,
    totalSteps: null,
    calculation: null,
    travelTimes: null,
    outputs: [],
    documents: {},
    error: null,
    startedAt: null,
    finishedAt: null,
  };
}

/** A job as one frame of its progress stream. */
export function frameOf(job: ComputeJob) {
  return {
    status: job.status,
    details: null,
    step: job.step,
    step_index: job.stepIndex,
    total_steps: job.totalSteps,
    calculation: job.calculation,
    travel_times: job.travelTimes,
    error: job.error,
    outputs: job.outputs.map((output) => output.name),
  };
}

/** A job as the compute API's job endpoints answer it. */
export function statusOf(job: ComputeJob): Job {
  return {
    simulation_id: job.simulationId,
    ...frameOf(job),
    started_at: job.startedAt?.toISOString() ?? null,
    finished_at: job.finishedAt?.toISOString() ?? null,
    outputs_expired_at: null,
  };
}
