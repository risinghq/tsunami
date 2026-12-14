import type { components } from "@tsdhn/api-client";

import type { ComputeJob } from "./compute-job.js";

type Overview = components["schemas"]["AdminOverview"];

/** The preview runs every job on this worker. */
export const PREVIEW_WORKER = "preview-worker";
/** A worker that went silent, so the page shows an offline row. */
const SILENT_WORKER = "gpu-01";
const SILENT_FOR_MS = 20 * 60_000;
const DAY_MS = 86_400_000;
const RECENT_JOBS = 50;

const iso = (date: Date | null) => date?.toISOString() ?? null;

function recentJob(job: ComputeJob): Overview["recent_jobs"][number] {
  return {
    simulation_id: job.simulationId,
    status: job.status,
    model: job.model,
    step: job.step,
    error: job.error,
    worker_id: job.startedAt === null ? null : PREVIEW_WORKER,
    created_at: job.createdAt.toISOString(),
    started_at: iso(job.startedAt),
    finished_at: iso(job.finishedAt),
  };
}

/** The admin overview the API would return for these jobs. */
export function previewOverview(jobs: Iterable<ComputeJob>, now = new Date()): Overview {
  const newestFirst = [...jobs].toSorted((a, b) => b.createdAt.getTime() - a.createdAt.getTime());
  const dayAgo = now.getTime() - DAY_MS;
  const withStatus = (status: ComputeJob["status"]) =>
    newestFirst.filter((job) => job.status === status);
  const finishedToday = (status: "completed" | "failed") =>
    withStatus(status).filter((job) => (job.finishedAt?.getTime() ?? 0) > dayAgo).length;
  const queued = withStatus("queued");
  const oldestQueued = queued.at(-1)?.createdAt ?? now;
  const running = withStatus("running");

  return {
    workers: [
      {
        worker_id: PREVIEW_WORKER,
        last_seen_at: now.toISOString(),
        online: true,
        jobs: running.map((job) => ({
          simulation_id: job.simulationId,
          model: job.model,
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
      oldest_queued_age_seconds: (now.getTime() - oldestQueued.getTime()) / 1000,
    },
    recent_jobs: newestFirst.slice(0, RECENT_JOBS).map(recentJob),
  };
}
