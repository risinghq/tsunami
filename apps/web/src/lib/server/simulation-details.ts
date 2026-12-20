import type { Simulation } from "#lib/server/db/schema.js";
import { outputsExpiredAt } from "#lib/server/jobs/output-specs.js";

/** What a user's pages may show of a run: never its lease, its worker or how that worker was checked. */
export type SimulationDetails = Omit<
  Simulation,
  | "userId"
  | "documents"
  | "attempt"
  | "availableAt"
  | "leaseToken"
  | "leaseExpiresAt"
  | "workerId"
  | "checkOf"
  | "verdict"
> & {
  /** Set once retention has deleted the run's files. Null while they exist. */
  outputsExpiredAt: Date | null;
};

export function toSimulationDetails(row: Simulation, now: Date): SimulationDetails {
  return {
    id: row.id,
    params: row.params,
    model: row.model,
    status: row.status,
    details: row.details,
    step: row.step,
    stepIndex: row.stepIndex,
    totalSteps: row.totalSteps,
    stepFraction: row.stepFraction,
    calculation: row.calculation,
    travelTimes: row.travelTimes,
    outputs: row.outputs,
    error: row.error,
    createdAt: row.createdAt,
    startedAt: row.startedAt,
    finishedAt: row.finishedAt,
    outputsExpiredAt: outputsExpiredAt(row.startedAt, now),
  };
}
