import type { Calculation, TravelTimes } from "@tsdhn/api-client";

import type { EarthquakeInput } from "#lib/schema/earthquake.js";
import type { Model } from "#lib/schema/model.js";
import type { ComputeJob } from "#lib/server/db/compute.js";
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

type Nullable<T> = { [K in keyof T]: T[K] | null };

type JobColumns = Nullable<
  Pick<
    ComputeJob,
    | "details"
    | "step"
    | "stepIndex"
    | "totalSteps"
    | "calculation"
    | "travelTimes"
    | "outputs"
    | "startedAt"
    | "finishedAt"
    | "outputsExpiredAt"
  >
>;

/** A simulation left-joined to its compute job, which may not exist yet. */
export type SimulationDetailsRow = Pick<
  Simulation,
  "id" | "userId" | "params" | "model" | "createdAt" | "submissionError"
> &
  JobColumns & {
    computeStatus: ComputeJob["status"] | null;
    computeError: ComputeJob["error"];
  };

export function toSimulationDetails(row: SimulationDetailsRow): SimulationDetails {
  const { computeStatus, computeError, submissionError, outputs, ...rest } = row;
  return {
    ...rest,
    submissionError,
    status: computeStatus ?? (submissionError === null ? "submitting" : "submission_failed"),
    error: computeError ?? submissionError,
    outputs: (outputs ?? []).map((output) => output.name),
  };
}
