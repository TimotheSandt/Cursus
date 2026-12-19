import type { Mastery, NotionState } from "./api";

/** Ordre d'affichage des niveaux de maîtrise, du plus avancé au moins avancé. */
export const MASTERY_ORDER: readonly Mastery[] = ["maitrise", "competent", "decouverte", "a_venir"];

/**
 * Libellé d'une notion à l'écran : sans les renvois aux extraits ([S1], [S2, S3]) que l'IA
 * recopiait parfois dans les notions des anciens cours.
 */
export function notionLabel(notion: string): string {
  return notion.replace(/\s*\[S\d+(?:\s*,\s*S?\d+)*\]/g, "").trim() || notion;
}

/** Nombre de notions par niveau de maîtrise (pour la barre en segments). */
export function masteryCounts(states: NotionState[]): Record<Mastery, number> {
  const counts: Record<Mastery, number> = { maitrise: 0, competent: 0, decouverte: 0, a_venir: 0 };
  for (const s of states) counts[s.mastery] += 1;
  return counts;
}

/**
 * Notions à montrer quand la liste est repliée : d'abord celles qu'on est en train d'apprendre
 * (découverte, compétent), puis les suivantes à venir, puis les maîtrisées ; au plus `limit`.
 */
export function previewNotions(states: NotionState[], limit: number): NotionState[] {
  const rank: Record<Mastery, number> = { decouverte: 0, competent: 1, a_venir: 2, maitrise: 3 };
  return states
    .map((s, i) => ({ s, i }))
    .sort((a, b) => rank[a.s.mastery] - rank[b.s.mastery] || a.i - b.i)
    .slice(0, limit)
    .map(({ s }) => s);
}
