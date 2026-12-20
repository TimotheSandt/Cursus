import type { CloudJob } from "./api";

export const CLOUD_STATUS: Record<CloudJob["status"], string> = {
  pending: "en attente",
  creating: "création de l'instance",
  running: "en cours",
  stopping: "arrêt demandé",
  done: "terminé",
  failed: "échec",
};

/** Une tâche encore en route (la page se recharge toute seule). */
export function cloudBusy(jobs: CloudJob[]): boolean {
  return jobs.some((j) => ["pending", "creating", "running", "stopping"].includes(j.status));
}

/** Montant en euros HT, lisible pour de petites sommes (centimes, puis millièmes). */
export function formatEur(value: number): string {
  const digits = value > 0 && value < 0.1 ? 3 : 2;
  return `${value.toLocaleString("fr-FR", { minimumFractionDigits: digits, maximumFractionDigits: digits })} € HT`;
}

/** Estimation d'une session GPU : durée réservée + environ 30 min de démarrage. */
export function gpuEstimate(hours: number, eurPerHour: number): number {
  return (hours + 0.5) * eurPerHour;
}
