import type { AIShare } from "./api";
import { formatUsd } from "./costs";

export const LIMIT_MIN = 0.1;
export const LIMIT_MAX = 1000;

/** Limite saisie (« 5 », « 2,50 ») en dollars ; null si elle n'est pas valable. */
export function parseLimit(text: string): number | null {
  const clean = text.trim().replace(",", ".");
  if (!/^\d+(\.\d+)?$/.test(clean)) return null;
  const value = Number(clean);
  return value >= LIMIT_MIN && value <= LIMIT_MAX ? value : null;
}

/** Limite écrite comme on la saisit : « 2,5 ». */
export function limitText(limit: number): string {
  return String(limit).replace(".", ",");
}

/** Part de la limite du mois déjà dépensée, de 0 à 100. */
export function usedPercent(share: Pick<AIShare, "limit_usd" | "spent_usd">): number {
  return Math.min(100, Math.round((share.spent_usd / share.limit_usd) * 100));
}

/** « 1,20 $ dépensés sur 5,00 $ ce mois-ci ». */
export function spentLine(share: Pick<AIShare, "limit_usd" | "spent_usd">): string {
  return `${formatUsd(share.spent_usd)} dépensés sur ${formatUsd(share.limit_usd)} ce mois-ci`;
}

/** État affiché, du plus bloquant au moins bloquant. */
export function shareStatus(share: AIShare): { label: string; ok: boolean } {
  if (!share.accepted) return { label: "en attente", ok: false };
  if (share.paused) return { label: "en pause", ok: false };
  if (share.spent_usd >= share.limit_usd) return { label: "limite atteinte", ok: false };
  return { label: "actif", ok: true };
}
