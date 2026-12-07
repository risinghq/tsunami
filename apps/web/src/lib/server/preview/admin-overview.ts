import type { components } from "@tsdhn/api-client";
import { desc, eq } from "drizzle-orm";

import { computeJob, type ComputeJob } from "#lib/server/db/compute.js";
import { simulation } from "#lib/server/db/schema.js";
import type { SimulationDatabase } from "#lib/server/simulation-repository.js";

type Overview = components["schemas"]["AdminOverview"];

/** The preview runs every job on this worker. */
export const PREVIEW_WORKER = "preview-worker";
/** A worker that went silent, so the page shows an offline row. */
const SILENT_WORKER = "gpu-01";
const SILENT_FOR_MS = 20 * 60_000;
const DAY_MS = 86_400_000;
const RECENT_JOBS = 50;

const iso = (date: Date | null) => date?.toISOString() ?? null;

type Row = { job: ComputeJob; model: string; createdAt: Date };

function recentJob({ job, model, createdAt }: Row): Overview["recent_jobs"][number] {
  return {
    simulation_id: job.simulationId,
    status: job.status,
    model,
    step: job.step,
    error: job.error,
    worker_id: job.startedAt === null ? null : PREVIEW_WORKER,
    created_at: createdAt.toISOString(),
    started_at: iso(job.startedAt),
    finished_at: iso(job.finishedAt),
  };
}

/** The admin overview the API would return for the jobs in the preview database. */
export async function previewOverview(db: SimulationDatabase, now = new Date()): Promise<Overview> {
  const rows: Row[] = await db
    .select({ job: computeJob, model: simulation.model, createdAt: simulation.createdAt })
    .from(computeJob)
    .innerJoin(simulation, eq(simulation.id, computeJob.simulationId))
    .orderBy(desc(simulation.createdAt));

  const dayAgo = now.getTime() - DAY_MS;
  const finishedToday = (status: string) =>
    rows.filter(({ job }) => job.status === status && (job.finishedAt?.getTime() ?? 0) > dayAgo)
      .length;
  const queued = rows.filter(({ job }) => job.status === "queued");
  const oldestQueued = Math.min(...queued.map(({ createdAt }) => createdAt.getTime()));
  const running = rows.filter(({ job }) => job.status === "running");

  return {
    workers: [
      {
        worker_id: PREVIEW_WORKER,
        last_seen_at: now.toISOString(),
        online: true,
        jobs: running.map(({ job, model }) => ({
          simulation_id: job.simulationId,
          model,
          step: job.step,
          started_at: iso(job.startedAt),
        })),
      },
      {
        worker_id: SILENT_WORKER,
        last_seen_at: new Date(now.getTime() - SILENT_FOR_MS).toISOString(),
        online: false,
        jobs: [],
      },
    ],
    queue: {
      queued: queued.length,
      running: running.length,
      completed_last_day: finishedToday("completed"),
      failed_last_day: finishedToday("failed"),
      oldest_queued_age_seconds: queued.length === 0 ? 0 : (now.getTime() - oldestQueued) / 1000,
    },
    recent_jobs: rows.slice(0, RECENT_JOBS).map(recentJob),
  };
}
