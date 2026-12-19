import type { CourseSource } from "./api";

/** Au-delà, les sources « autres » sont repliées derrière un bandeau. */
export const FOLDED_FROM = 4;

/**
 * Sépare les sources montrées d'emblée (essentielles, puis pépites) de celles repliées.
 * Les autres restent visibles s'il y en a peu ; sans aucune source classée, les premières
 * (déjà triées par importance) sont montrées.
 */
export function splitSources(sources: CourseSource[]): { shown: CourseSource[]; folded: CourseSource[] } {
  const ranked = [
    ...sources.filter((s) => s.tier === "essentielle"),
    ...sources.filter((s) => s.tier === "pepite"),
  ];
  const others = sources.filter((s) => s.tier === "autre");
  if (others.length < FOLDED_FROM) return { shown: [...ranked, ...others], folded: [] };
  if (ranked.length === 0) return { shown: others.slice(0, 3), folded: others.slice(3) };
  return { shown: ranked, folded: others };
}

/** « Citée dans 2 leçons · proposée dans 1 » */
export function sourceUsage(source: CourseSource): string {
  const parts: string[] = [];
  if (source.base) parts.push("base du cours");
  const n = source.cited_in.length;
  if (n) parts.push(`citée dans ${n} leçon${n > 1 ? "s" : ""}`);
  const m = source.suggested_in.length;
  if (m) parts.push(`proposée dans ${m} leçon${m > 1 ? "s" : ""}`);
  return parts.join(" · ");
}
