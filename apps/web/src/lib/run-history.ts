import { formatSeconds } from "#lib/admin-overview.js";
import type { JobEventKind } from "#lib/schema/job.js";
import { stepLabel } from "#lib/simulation-status.js";

/** What the admin run page says of a job's events. */

export interface HistoryEvent {
  id: number;
  kind: JobEventKind;
  attempt: number;
  worker_name: string | null;
  revision: string | null;
  step: string | null;
  error_type: string | null;
  message: string | null;
  traceback: string | null;
  created_at: Date;
}

export interface HistoryEntry {
  id: number;
  label: string;
  /** The worker and its code for a claim, the step that was cut short for an ending. */
  detail: string | null;
  /** "MemoryError: out of memory". */
  error: string | null;
  traceback: string | null;
  at: Date;
  /** How long the worker spent on it: "3 min", or "lleva 3 min" for what still runs. */
  spent: string | null;
  tone: "neutral" | "danger";
}

const LABEL: Record<Exclude<JobEventKind, "step">, string> = {
  claimed: "Un equipo la tomó",
  completed: "Terminó",
  released: "El equipo la devolvió a la cola",
  retried: "Falló y se vuelve a intentar",
  failed: "Falló",
  lapsed: "El equipo dejó de responder",
  stopped: "Se detuvo porque falló la otra parte",
};

const PROBLEMS = new Set<JobEventKind>(["retried", "failed", "lapsed"]);

/** Between these events and the next one a worker is computing. */
const WORKING = new Set<JobEventKind>(["claimed", "step"]);

function detailOf(event: HistoryEvent): string | null {
  if (event.kind === "claimed") {
    const code = event.revision === null ? null : `código ${event.revision.slice(0, 7)}`;
    return [`Intento ${event.attempt}`, event.worker_name, code]
      .filter((part) => part !== null)
      .join(" · ");
  }
  if (event.kind === "step" || event.kind === "completed" || event.step === null) return null;
  return `En el paso: ${stepLabel(event.step)}`;
}

function errorOf({ error_type: type, message }: HistoryEvent): string | null {
  const parts = [type, message].filter((part) => part !== null && part !== "");
  return parts.length === 0 ? null : parts.join(": ");
}

function spentOf(event: HistoryEvent, next: HistoryEvent | undefined, now: Date): string | null {
  if (!WORKING.has(event.kind)) return null;
  const end = next?.created_at ?? now;
  const time = formatSeconds((end.getTime() - event.created_at.getTime()) / 1000);
  return next === undefined ? `lleva ${time}` : time;
}

/** One job's events, oldest first, as the page lists them. */
export function historyOf(events: readonly HistoryEvent[], now: Date): HistoryEntry[] {
  return events.map((event, i) => ({
    id: event.id,
    label: event.kind === "step" ? stepLabel(event.step) : LABEL[event.kind],
    detail: detailOf(event),
    error: errorOf(event),
    traceback: event.traceback,
    at: event.created_at,
    spent: spentOf(event, events.at(i + 1), now),
    tone: PROBLEMS.has(event.kind) ? "danger" : "neutral",
  }));
}

const logTime = new Intl.DateTimeFormat("es-PE", {
  day: "2-digit",
  month: "short",
  hour: "2-digit",
  minute: "2-digit",
  second: "2-digit",
  hourCycle: "h23",
  timeZone: "America/Lima",
});

/** "21 dic, 09:03:07" in Peru time, to the second so it can be matched with a worker's log. */
export function formatLogTime(date: Date): string {
  return logTime.format(date);
}
