import type { Calculation, Job, TravelTimes } from "@tsdhn/api-client";

import type { EarthquakeInput } from "#lib/schema/earthquake.js";
import type { Model } from "#lib/schema/model.js";
import type { Simulation } from "#lib/server/db/schema.js";

export type SimulationDetails = {
  id: string;
  userId: string;
  params: EarthquakeInput;
  model: Model;
  createdAt: Date;
  submissionError: string | null;
  status: string;
  details: string | null;
  step: string | null;
  stepIndex: number | null;
  totalSteps: number | null;
  calculation: Calculation | null;
  travelTimes: TravelTimes | null;
  error: string | null;
  outputs: string[];
  startedAt: Date | null;
  finishedAt: Date | null;
  /** Set after retention deletes the job's files. Null while they exist. */
  outputsExpiredAt: Date | null;
};

function dateOf(value: string | null | undefined): Date | null {
  return value === null || value === undefined ? null : new Date(value);
}

/** A simulation with its compute job, which does not exist until the submission succeeds. */
export function toSimulationDetails(
  simulation: Simulation,
  job: Job | undefined,
): SimulationDetails {
  const { submissionError } = simulation;
  return {
    ...simulation,
    status: job?.status ?? (submissionError === null ? "submitting" : "submission_failed"),
    details: job?.details ?? null,
    step: job?.step ?? null,
    stepIndex: job?.step_index ?? null,
    totalSteps: job?.total_steps ?? null,
    calculation: job?.calculation ?? null,
    travelTimes: job?.travel_times ?? null,
    error: job?.error ?? submissionError,
    outputs: job?.outputs ?? [],
    startedAt: dateOf(job?.started_at),
    finishedAt: dateOf(job?.finished_at),
    outputsExpiredAt: dateOf(job?.outputs_expired_at),
  };
}
