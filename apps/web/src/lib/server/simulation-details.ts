import type { Job, Simulation } from "#lib/server/db/schema.js";
import { outputsExpiredAt } from "#lib/server/jobs/output-specs.js";
import type { JobProgress } from "#lib/simulation-status.js";

/** What a user's pages may show of a run: never its leases, its workers or how they were checked. */
export type SimulationDetails = Omit<Simulation, "userId" | "documents" | "checkOf" | "verdict"> & {
  /** The run's jobs, the wave first. */
  jobs: JobProgress[];
  /** Set once retention has deleted the run's files. Null while they exist. */
  outputsExpiredAt: Date | null;
};

export type SimulationWithJobs = Simulation & { jobs: Job[] };

const KIND_ORDER = { wave: 0, flood: 1 } as const;

function toJobProgress(row: Job): JobProgress {
  return {
    kind: row.kind,
    status: row.status,
    step: row.step,
    stepIndex: row.stepIndex,
    totalSteps: row.totalSteps,
    stepFraction: row.stepFraction,
  };
}

export function toSimulationDetails(row: SimulationWithJobs, now: Date): SimulationDetails {
  return {
    id: row.id,
    params: row.params,
    model: row.model,
    status: row.status,
    details: row.details,
    jobs: row.jobs.toSorted((a, b) => KIND_ORDER[a.kind] - KIND_ORDER[b.kind]).map(toJobProgress),
    calculation: row.calculation,
    travelTimes: row.travelTimes,
    outputs: row.outputs,
    error: row.error,
    createdAt: row.createdAt,
    startedAt: row.startedAt,
    finishedAt: row.finishedAt,
    visibility: row.visibility,
    outputsExpiredAt: outputsExpiredAt(row.startedAt, now),
  };
}
