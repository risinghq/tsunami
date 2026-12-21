import { currentJob, type Progress, progressOf } from "#lib/simulation-status.js";
import type { SimulationDetails } from "#lib/server/simulation-details.js";

/** What a row of the simulation list needs, so the list never ships travel-time tables. */
export interface SimulationSummary {
  id: string;
  createdAt: Date;
  status: string;
  magnitude: number;
  latitude: number;
  longitude: number;
  /** The engine's one-line verdict, once the source is calculated. */
  warning: string | null;
  progress: Progress | null;
}

function progressOfRun(sim: SimulationDetails): Progress | null {
  const job = currentJob(sim.jobs);
  return job && (sim.status === "running" || sim.status === "queued") ? progressOf(job) : null;
}

export function summarize(sim: SimulationDetails): SimulationSummary {
  return {
    id: sim.id,
    createdAt: sim.createdAt,
    status: sim.status,
    magnitude: sim.params.Mw,
    latitude: sim.params.lat0,
    longitude: sim.params.lon0,
    warning: sim.calculation?.tsunami_warning ?? null,
    progress: progressOfRun(sim),
  };
}
