type Tone = "neutral" | "active" | "success" | "danger";

export interface StatusMeta {
  label: string;
  tone: Tone;
}

const STATUS: Record<string, StatusMeta> = {
  submitting: { label: "Enviando", tone: "active" },
  submission_failed: { label: "No se envió", tone: "danger" },
  queued: { label: "En cola", tone: "neutral" },
  running: { label: "En curso", tone: "active" },
  completed: { label: "Lista", tone: "success" },
  failed: { label: "Falló", tone: "danger" },
};

export function statusMeta(status: string): StatusMeta {
  return STATUS[status] ?? { label: status, tone: "neutral" };
}

/** The status will not change by itself. */
export function isFinished(status: string): boolean {
  return status === "completed" || status === "failed" || status === "submission_failed";
}

/** The compute service never received the simulation, so it can be sent again. */
export function canResubmit(status: string): boolean {
  return status === "submitting" || status === "submission_failed";
}

/** A status that moves on its own and is worth watching. */
export function isInFlight(status: string): boolean {
  return status === "queued" || status === "running";
}

const STEP_LABEL: Partial<Record<string, string>> = {
  fault_plane: "Plano de falla",
  uplift: "Deformación del fondo marino",
  propagation: "Propagación del tsunami",
  max_height_map: "Mapa de alturas máximas",
  mareogram: "Mareogramas por puerto",
  arrival_times: "Grilla de tiempos de arribo",
  arrival_map: "Mapa de tiempos de arribo",
  forecast: "Propagación del tsunami",
};

/** The worker's step in the user's words. */
export function stepLabel(step: string | null): string {
  return (step === null ? undefined : STEP_LABEL[step]) ?? "Preparando el cálculo";
}

export type MilestoneState = "done" | "current" | "pending";

export interface Milestone {
  label: string;
  state: MilestoneState;
}

/** Worker steps that come after the wave has crossed the ocean. */
const AFTER_PROPAGATION = new Set(["max_height_map", "mareogram", "arrival_times", "arrival_map"]);

/**
 * What a running simulation has finished, in the user's words. Each milestone
 * is settled by a fact the job already reports, so the list never claims work
 * the worker has not done.
 */
export function milestonesOf(job: {
  status: string;
  step: string | null;
  hasSource: boolean;
  hasArrivals: boolean;
}): Milestone[] {
  const done = [
    job.status === "running" || job.status === "completed",
    job.hasSource,
    job.hasArrivals,
    job.status === "completed" || (job.step !== null && AFTER_PROPAGATION.has(job.step)),
    job.status === "completed",
  ];
  const labels = [
    "Recibida",
    "Fuente del sismo",
    "Llegada a los puertos",
    "Propagación de la ola",
    "Mapas y mareogramas",
  ];
  const current = done.indexOf(false);
  return labels.map((label, i) => ({
    label,
    state: done[i] ? "done" : i === current ? "current" : "pending",
  }));
}

export interface Progress {
  /** What the worker is doing now, in the user's words. */
  label: string;
  /** 0 to 100, or null when the worker has not started a step. */
  percent: number | null;
  /** "3 de 8", or null. */
  position: string | null;
}

export function progressOf(job: {
  status: string;
  step: string | null;
  stepIndex: number | null;
  totalSteps: number | null;
}): Progress {
  if (job.status === "submitting") {
    return { label: "Enviando al servicio de cálculo", percent: null, position: null };
  }
  if (job.status === "queued") {
    return { label: "Esperando su turno en la cola", percent: null, position: null };
  }
  const label = stepLabel(job.step);
  if (job.stepIndex === null || job.totalSteps === null || job.totalSteps === 0) {
    return { label, percent: null, position: null };
  }
  return {
    label,
    // A step in progress counts as half done so the bar moves from the first step.
    percent: Math.round(((job.stepIndex - 0.5) / job.totalSteps) * 100),
    position: `${job.stepIndex} de ${job.totalSteps}`,
  };
}
