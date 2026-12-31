import type { AIRoleKey, CostEstimate, CostTotals } from "./api";

const NBSP = /[\u00a0\u202f]/g;

/** Montant en dollars, lisible : « 0 $ », « < 0,01 $ », « 0,042 $ », « 12,30 $ ». */
export function formatUsd(amount: number): string {
  if (amount === 0) return "0 $";
  if (amount > 0 && amount < 0.01) return "< 0,01 $";
  const text = amount.toLocaleString("fr-FR", {
    minimumFractionDigits: 2,
    maximumFractionDigits: amount < 1 ? 3 : 2,
  });
  return `${text.replace(NBSP, " ")} $`;
}

/** Nombre de jetons abrégé : « 850 », « 12,3 k », « 1,5 M ». */
export function formatTokens(count: number): string {
  const short = (value: number, unit: string) =>
    `${value.toLocaleString("fr-FR", { maximumFractionDigits: 1 }).replace(NBSP, " ")} ${unit}`;
  if (count >= 1_000_000) return short(count / 1_000_000, "M");
  if (count >= 1_000) return short(count / 1_000, "k");
  return String(Math.round(count));
}

/** Émissions estimées, lisibles : « 0 g », « < 0,1 g », « 3,4 g », « 120 g », « 1,25 kg ». */
export function formatCo2(grams: number): string {
  const fr = (value: number, digits: number) =>
    value.toLocaleString("fr-FR", { maximumFractionDigits: digits }).replace(NBSP, " ");
  if (grams === 0) return "0 g CO₂e";
  if (grams < 0.1) return "< 0,1 g CO₂e";
  if (grams >= 1000) return `${fr(grams / 1000, 2)} kg CO₂e`;
  return `${fr(grams, grams < 10 ? 1 : 0)} g CO₂e`;
}

/** Énergie estimée : « 0,8 Wh », « 1,2 kWh ». */
export function formatEnergy(wh: number): string {
  const fr = (value: number, digits: number) =>
    value.toLocaleString("fr-FR", { maximumFractionDigits: digits }).replace(NBSP, " ");
  if (wh >= 1000) return `${fr(wh / 1000, 2)} kWh`;
  return `${fr(wh, wh < 10 ? 1 : 0)} Wh`;
}

/** Dépense totale d'un groupe : argent dépensé + abonnement (équivalent API) + offert par un ami. */
export function spent(t: CostTotals): number {
  return t.cost_usd + t.included_usd + t.offered_usd;
}

/** Résumé d'un groupe d'appels : « 1,20 $ · 3 appels · 12 k jetons » (+ abonnement, inconnus). */
export function totalsLine(t: CostTotals): string {
  const parts = [formatUsd(t.cost_usd)];
  if (t.included_usd > 0) parts.push(`+ ${formatUsd(t.included_usd)} inclus dans l'abonnement`);
  if (t.offered_usd > 0) parts.push(`+ ${formatUsd(t.offered_usd)} offerts par un ami`);
  parts.push(`${t.calls} appel${t.calls > 1 ? "s" : ""}`);
  parts.push(`${formatTokens(t.input_tokens)} jetons lus, ${formatTokens(t.output_tokens)} écrits`);
  if (t.unpriced_calls > 0) parts.push(`${t.unpriced_calls} sans tarif`);
  parts.push(`≈ ${formatCo2(t.co2_g)} (estimation)`);
  return parts.join(" · ");
}

export const ROLE_LABELS: Record<AIRoleKey, string> = {
  main: "IA principale",
  light: "IA économique",
  review: "IA de revue",
};

export const KIND_LABELS: Record<string, string> = {
  claude_subscription: "Claude (abonnement)",
  anthropic: "Claude (clé API)",
  gemini: "Gemini",
  openai: "OpenAI",
  mistral: "Mistral",
  openrouter: "OpenRouter",
  ovh_ai_endpoints: "OVH AI Endpoints",
  ollama: "Ollama (local)",
  openai_compatible: "Service compatible OpenAI",
};

/** D'où vient l'estimation, en clair. */
export function basisLabel(basis: CostEstimate["basis"]): string {
  if (basis === "history") return "d'après tes générations précédentes";
  if (basis === "mixed") return "en partie d'après tes générations précédentes";
  return "ordre de grandeur (pas encore d'historique)";
}

/** Jours sans appel ajoutés (à 0) entre le premier et `today`, pour un graphique régulier. */
export function fillDays<T>(
  days: { day: string; totals: T }[],
  count: number,
  today: string,
  empty: T,
): { day: string; totals: T }[] {
  const byDay = new Map(days.map((d) => [d.day, d.totals]));
  const end = new Date(`${today}T00:00:00Z`);
  const out: { day: string; totals: T }[] = [];
  for (let i = count - 1; i >= 0; i--) {
    const day = new Date(end.getTime() - i * 86_400_000).toISOString().slice(0, 10);
    out.push({ day, totals: byDay.get(day) ?? empty });
  }
  return out;
}

export const EMPTY_TOTALS: CostTotals = {
  calls: 0,
  input_tokens: 0,
  output_tokens: 0,
  cost_usd: 0,
  included_usd: 0,
  offered_usd: 0,
  unpriced_calls: 0,
  energy_wh: 0,
  co2_g: 0,
};
