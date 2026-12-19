import type { Level, Paper } from "./api";

/** Cours appuyé sur des papiers : proposé par défaut quand le parcours va jusqu'à avancé. */
export function papersByDefault(levelEnd: Level): boolean {
  return levelEnd === "avance" || levelEnd === "expert";
}

/** « A. Lovelace, A. Turing et al. · 2021 · Nature » */
export function paperByline(paper: Paper): string {
  const names = paper.authors.slice(0, 3).join(", ") + (paper.authors.length > 3 ? " et al." : "");
  return [names, paper.year, paper.venue].filter(Boolean).join(" · ");
}
