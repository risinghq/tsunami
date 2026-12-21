import type { Model } from "#lib/schema/model.js";
import type { jobEvent, NewJob, worker } from "#lib/server/db/schema.js";

import { stepsFor } from "./canned.js";

type NewJobEvent = typeof jobEvent.$inferInsert;

export const PREVIEW_WORKER_ID = "preview-worker";
const REVISION = "5f0c1e7a9b3d4826c1f7e0a2b4d6985c3e1f7a20";

/** The machine that ran the preview's jobs. */
export function previewWorker(now: number): typeof worker.$inferInsert {
  return {
    id: PREVIEW_WORKER_ID,
    name: "nodo-1",
    institution: "Tsunami",
    tokenHash: "preview",
    createdAt: new Date(now),
    approvedAt: new Date(now),
    lastSeenAt: new Date(now),
    revision: REVISION,
  };
}

const MEMORY_ERROR = {
  errorType: "MemoryError",
  message: "Allocation failed (probably too large).",
  traceback: `Traceback (most recent call last):
  File "tsdhn_services/worker/workspace.py", line 220, in run
    return run_simulation(
  File "tsdhn/engine.py", line 200, in run_simulation
    return SimulationEngine().run(request, on_progress=on_progress)
  File "tsdhn/engine.py", line 140, in run
    run_legacy(request.input, runtime.model_dir, request.work_dir, on_stage)
  File "tsdhn/legacy/model.py", line 79, in run_legacy
    waves = propagate(plane.window, sea_floor, model_dir, work_dir / CHECKPOINT)
MemoryError: Allocation failed (probably too large).
`,
};

/** The events that left `job` as it stands: a failed job breaks at the same step twice. */
export function historyFor(job: NewJob, model: Model, now: number): NewJobEvent[] {
  if (!job.startedAt) return [];
  const start = job.startedAt.getTime();
  const reached = stepsFor(model, job.kind).slice(0, job.stepIndex ?? 0);
  const attempts = job.status === "failed" && reached.length > 0 ? 2 : 1;
  const end = job.finishedAt?.getTime() ?? now;
  const slot = (end - start) / (attempts * (reached.length + 1));

  const events = Array.from({ length: attempts }, (_, i) => {
    const attempt = i + 1;
    const from = start + i * (reached.length + 1) * slot;
    const base = { jobId: job.id, attempt, workerId: job.workerId, revision: REVISION };
    const started: NewJobEvent[] = [
      { ...base, kind: "claimed", createdAt: new Date(from) },
      ...reached.map((step, index) => ({
        ...base,
        kind: "step" as const,
        step,
        createdAt: new Date(from + (index + 1) * slot),
      })),
    ];
    if (attempt === attempts) return started;
    const broke = new Date(from + (reached.length + 1) * slot);
    return [
      ...started,
      {
        ...base,
        ...MEMORY_ERROR,
        kind: "retried" as const,
        step: reached.at(-1),
        createdAt: broke,
      },
    ];
  }).flat();

  if (!job.finishedAt) return events;
  const last = { jobId: job.id, attempt: attempts, workerId: job.workerId, revision: REVISION };
  const createdAt = job.finishedAt;
  if (job.status === "completed") return [...events, { ...last, kind: "completed", createdAt }];
  if (reached.length === 0) return [{ ...last, kind: "stopped", createdAt }];
  return [...events, { ...last, ...MEMORY_ERROR, kind: "failed", step: reached.at(-1), createdAt }];
}
