import type { AIShare, ModelRule } from "./api";
import { modelLabel } from "./models";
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

/** Règle prête à être envoyée : une liste vide ne veut rien dire. */
export function ruleReady(rule: ModelRule): boolean {
  return rule.models_mode === "all" || rule.models.length > 0;
}

export function sameRule(a: ModelRule, b: ModelRule): boolean {
  if (a.models_mode !== b.models_mode) return false;
  if (a.models_mode === "all") return true;
  return a.models.length === b.models.length && a.models.every((m) => b.models.includes(m));
}

export function toggleModel(rule: ModelRule, model: string): ModelRule {
  const models = rule.models.includes(model)
    ? rule.models.filter((m) => m !== model)
    : [...rule.models, model];
  return { ...rule, models };
}

/** « Tous les modèles », « Seulement a, b », « Tous sauf a ». */
export function ruleLine(rule: ModelRule): string {
  if (rule.models_mode === "all") return "Tous les modèles";
  return `${rule.models_mode === "only" ? "Seulement" : "Tous sauf"} ${rule.models.map(modelLabel).join(", ")}`;
}
