import { formatDuration } from "#lib/arrivals.js";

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

/** The last 8 characters of a simulation id, enough to tell jobs apart in a list. */
export function shortId(id: string): string {
  return id.slice(-8);
}
