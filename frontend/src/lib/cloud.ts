import type { CloudJob, GpuFlavor, GpuModel } from "./api";

export const CLOUD_STATUS: Record<CloudJob["status"], string> = {
  proposed: "à valider",
  pending: "en attente",
  creating: "création de l'instance",
  running: "en cours",
  stopping: "arrêt demandé",
  done: "terminé",
  failed: "échec",
  rejected: "refusée",
  expired: "non validée à temps",
};

const LIVE: CloudJob["status"][] = ["proposed", "pending", "creating", "running", "stopping"];

/** Une tâche encore en route ou en attente (la page se recharge toute seule). */
export function cloudBusy(jobs: CloudJob[]): boolean {
  return jobs.some((j) => LIVE.includes(j.status));
}

/** Session GPU en cours (ou qui démarre) d'une connexion. */
export function gpuSessionOf(jobs: CloudJob[], connectionId: number): CloudJob | undefined {
  return jobs.find((j) => j.purpose === "gpu" && j.connection_id === connectionId && LIVE.includes(j.status));
}

/** Montant en euros HT, lisible pour de petites sommes (centimes, puis millièmes). */
export function formatEur(value: number): string {
  const digits = value > 0 && value < 0.1 ? 3 : 2;
  return `${value.toLocaleString("fr-FR", { minimumFractionDigits: digits, maximumFractionDigits: digits })} € HT`;
}

/** « 25 min », « 1 h 20 ». */
export function formatMinutes(minutes: number): string {
  if (minutes < 60) return `${minutes} min`;
  const h = Math.floor(minutes / 60);
  const m = minutes % 60;
  return m ? `${h} h ${String(m).padStart(2, "0")}` : `${h} h`;
}

/** Estimation d'une session GPU : durée réservée + démarrage (payé aussi). */
export function gpuEstimate(hours: number, eurPerHour: number, startMinutes = 30): number {
  return (hours + startMinutes / 60) * eurPerHour;
}

/** Le GPU a-t-il assez de mémoire pour le modèle ? (taille inconnue : on ne sait pas) */
export function gpuFits(flavor: GpuFlavor, model: GpuModel | undefined): boolean {
  return !model || flavor.vram_gb >= model.need_gb;
}
