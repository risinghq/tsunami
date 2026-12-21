import { formatWhen } from "#lib/format.js";

export interface WorkerSignals {
  approved_at: string | null;
  last_seen_at: string | null;
  revoked_at: string | null;
  online: boolean;
}

export type PresenceTone = "online" | "pending" | "off";

export function isPending(worker: WorkerSignals): boolean {
  return worker.revoked_at === null && worker.approved_at === null;
}

export function presenceTone(worker: WorkerSignals): PresenceTone {
  if (isPending(worker)) return "pending";
  return worker.online ? "online" : "off";
}

export function presence(worker: WorkerSignals, now: Date): string {
  if (worker.revoked_at !== null) {
    return `Sin acceso desde ${formatWhen(new Date(worker.revoked_at), now)}`;
  }
  if (isPending(worker)) return "Pendiente de aprobación";
  if (worker.online) return "En línea";
  if (worker.last_seen_at !== null) {
    return `Última señal ${formatWhen(new Date(worker.last_seen_at), now)}`;
  }
  return "Aún no se conecta";
}
