import { formatDuration } from "#lib/arrivals.js";
import { stepLabel } from "#lib/simulation-status.js";

const MODEL_LABEL: Partial<Record<string, string>> = { forecast: "Pronóstico", legacy: "DHN" };

export function modelLabel(model: string): string {
  return MODEL_LABEL[model] ?? model;
}

/** "40 s" under a minute, then "12 min" or "1 h 5 min". */
export function formatSeconds(seconds: number): string {
  if (seconds < 60) return `${Math.max(0, Math.round(seconds))} s`;
  return formatDuration(seconds / 60);
}

/** "duró 3 min" for a finished job, "lleva 3 min" for one still running; null before it starts. */
export function runTime(
  startedAt: string | null | undefined,
  finishedAt: string | null | undefined,
  now: Date,
): string | null {
  if (startedAt === null || startedAt === undefined) return null;
  const finished = finishedAt !== null && finishedAt !== undefined;
  const end = finished ? new Date(finishedAt) : now;
  const seconds = (end.getTime() - new Date(startedAt).getTime()) / 1000;
  return `${finished ? "duró" : "lleva"} ${formatSeconds(seconds)}`;
}

const VERDICT_LABEL = { match: "Coincide", mismatch: "No coincide" } as const;

interface RunSignals {
  status: string;
  step: string | null;
  worker_names: string[];
  started_at: string | null;
  finished_at: string | null;
  verdict: keyof typeof VERDICT_LABEL | null;
}

/** The line under a run in the list: its step, who computes it, how long and the check's result. */
export function runDetail(run: RunSignals, now: Date): string {
  const parts = [
    run.status === "running" ? stepLabel(run.step) : null,
    run.worker_names.length > 0 ? `en ${run.worker_names.join(", ")}` : null,
    runTime(run.started_at, run.finished_at, now),
    run.verdict === null ? null : VERDICT_LABEL[run.verdict],
  ];
  return parts.filter((part) => part !== null).join(" · ");
}

/** The last 8 characters of a simulation id, enough to tell jobs apart in a list. */
export function shortId(id: string): string {
  return id.slice(-8);
}
