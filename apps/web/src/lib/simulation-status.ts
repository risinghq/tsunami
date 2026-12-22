type Tone = "neutral" | "active" | "success" | "danger";

export interface StatusMeta {
  label: string;
  tone: Tone;
}

const STATUS: Record<string, StatusMeta> = {
  queued: { label: "En cola", tone: "neutral" },
  running: { label: "En curso", tone: "active" },
  completed: { label: "Completada", tone: "success" },
  failed: { label: "Falló", tone: "danger" },
};

export function statusMeta(status: string): StatusMeta {
  return STATUS[status] ?? { label: status, tone: "neutral" };
}

/** The status will not change by itself. */
export function isFinished(status: string): boolean {
  return status === "completed" || status === "failed";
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
  inundation: "Inundación de la costa",
};

/** The worker's step in the user's words. */
export function stepLabel(step: string | null): string {
  return (step === null ? undefined : STEP_LABEL[step]) ?? "Preparando el cálculo";
}

export type MilestoneState = "done" | "current" | "pending";

export interface Milestone {
  label: string;
  state: MilestoneState;
  /** 0 to 100 for the current milestone when its job reports a share, or null. */
  percent: number | null;
}

/** One job of a run: the wave, or the flood of a coast that runs beside it. */
export interface JobProgress {
  kind: "wave" | "flood";
  status: string;
  step: string | null;
  stepIndex: number | null;
  totalSteps: number | null;
  stepFraction: number | null;
}

/** The job whose progress the user follows: the first unfinished one, the wave first. */
export function currentJob(jobs: readonly JobProgress[]): JobProgress | undefined {
  return jobs.find((job) => job.status !== "completed") ?? jobs.at(-1);
}

/** Wave steps that come after the wave has crossed the ocean. */
const AFTER_PROPAGATION = new Set(["max_height_map", "mareogram", "arrival_times", "arrival_map"]);

/**
 * What a running simulation has finished, in the user's words. Each milestone
 * is settled by a fact the jobs already report, so the list never claims work
 * a worker has not done.
 */
export function milestonesOf(run: {
  status: string;
  jobs: readonly JobProgress[];
  hasSource: boolean;
  hasArrivals: boolean;
}): Milestone[] {
  const completed = (job: JobProgress | undefined) => job?.status === "completed";
  const wave = run.jobs.find((job) => job.kind === "wave");
  const flood = run.jobs.find((job) => job.kind === "flood");
  const step = wave?.step ?? null;
  const crossed = completed(wave) || (step !== null && AFTER_PROPAGATION.has(step));
  const milestones: [label: string, done: boolean][] = [
    ["Recibida", run.status === "completed" || run.status === "running"],
    ["Fuente del sismo", run.hasSource],
    ["Llegada a los puertos", run.hasArrivals],
    ["Propagación de la ola", crossed],
    flood ? ["Inundación de la costa", completed(flood)] : ["Mapas y mareogramas", completed(wave)],
  ];
  const current = milestones.findIndex(([, done]) => !done);
  const share = currentJob(run.jobs)?.stepFraction ?? null;
  return milestones.map(([label, done], i) => ({
    label,
    state: done ? "done" : i === current ? "current" : "pending",
    percent: i === current && share !== null ? Math.round(share * 100) : null,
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
  stepFraction: number | null;
}): Progress {
  if (job.status === "queued") {
    return { label: "Esperando su turno en la cola", percent: null, position: null };
  }
  const label = stepLabel(job.step);
  if (job.stepIndex === null || job.totalSteps === null || job.totalSteps === 0) {
    return { label, percent: null, position: null };
  }
  return {
    label,
    // A step that does not say how far it is counts as half done, so the bar moves from the first.
    percent: Math.round(((job.stepIndex - 1 + (job.stepFraction ?? 0.5)) / job.totalSteps) * 100),
    position: `${job.stepIndex} de ${job.totalSteps}`,
  };
}
