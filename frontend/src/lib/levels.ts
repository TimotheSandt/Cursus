import type { NodeState } from "./path";
import type { Course, CourseLevel, CourseModule, LessonKind, LessonSummary } from "./api";

/** Libellé d'une étape qui n'est pas une simple leçon (null pour une leçon). */
export const KIND_LABELS: Record<LessonKind, string | null> = {
  lesson: null,
  test: "📝 Test de module",
  exam: "🎓 Examen du niveau",
  recap: "⚡ Résumé express",
};

/** « ✓ Validé (examen) », « ✓ Validé (résumé express) », ou null si le niveau n'est pas validé. */
export function validatedLabel(level: Pick<CourseLevel, "validated" | "validated_by">): string | null {
  if (!level.validated) return null;
  if (level.validated_by === "exam") return "✓ Validé (examen)";
  if (level.validated_by === "recap") return "✓ Validé (résumé express)";
  if (level.validated_by === "essentiel") return "✓ Essentiel revu";
  return "✓ Validé";
}

/** Chapitre de la partie « pour aller plus loin » (facultative, hors du cours). */
export function isFurther(level: Pick<CourseLevel, "part">): boolean {
  return level.part === "plus_loin";
}

type Routed = Pick<CourseLevel, "path">;

/** Route d'un niveau : noms des chemins pris à chaque séparation (vide : tronc commun). */
const pathOf = (level: Routed): string[] => level.path ?? [];

/** On passe par `path` pour suivre `other` (ou c'est le même chemin). */
function leadsTo(path: string[], other: string[]): boolean {
  return path.every((name, i) => other[i] === name);
}

/** Route lisible : « Texte › Agents ». */
export function routeLabel(path: string[]): string {
  return path.join(" › ");
}

/**
 * Premier niveau pas encore validé (celui où en est l'élève), ou null si tout est validé. Parcours
 * qui se sépare : sur la route qui mène au chemin commencé (null s'il reste à choisir).
 */
export function currentLevel(levels: CourseLevel[], chosenPath: string[] = []): CourseLevel | null {
  return levels.find((l) => !l.validated && !isFurther(l) && leadsTo(pathOf(l), chosenPath)) ?? null;
}

/**
 * Le niveau demandé, avec ses voisins dans l'ordre du parcours. Parcours qui se sépare : on reste
 * sur la route du niveau ; `fork` : juste après lui, il y a un chemin à choisir.
 */
export function findLevel(
  levels: CourseLevel[],
  levelId: number,
): {
  level: CourseLevel;
  index: number;
  total: number;
  previous: CourseLevel | null;
  next: CourseLevel | null;
  fork: boolean;
} | null {
  const level = levels.find((l) => l.id === levelId);
  if (!level) return null;
  const here = pathOf(level);
  const route = levels.filter((l) => leadsTo(pathOf(l), here));
  const index = route.indexOf(level);
  const next = route[index + 1] ?? null;
  return {
    level,
    index,
    total: route.length,
    previous: route[index - 1] ?? null,
    next,
    fork: next === null && levels.some((l) => pathOf(l).length > here.length && leadsTo(here, pathOf(l))),
  };
}

export type PathTree = {
  path: string[];
  levels: CourseLevel[];
  children: PathTree[];
  /** Une étape y est faite (ou dans une de ses suites). */
  started: boolean;
  /** Fini : ses niveaux, et une suite jusqu'au bout s'il se sépare, sont validés. */
  done: boolean;
};

/** Niveaux d'un parcours en arbre : le tronc commun, puis les chemins qui en partent. */
export function pathTree(levels: CourseLevel[], path: string[] = []): PathTree {
  const own = levels.filter((l) => pathOf(l).length === path.length && leadsTo(path, pathOf(l)));
  const names = new Set(
    levels
      .filter((l) => pathOf(l).length > path.length && leadsTo(path, pathOf(l)))
      .map((l) => pathOf(l)[path.length]),
  );
  const children = [...names].map((name) => pathTree(levels, [...path, name]));
  return {
    path,
    levels: own,
    children,
    started: own.some((l) => l.validated || l.lessons_completed > 0) || children.some((c) => c.started),
    done: own.every((l) => l.validated) && (children.length === 0 || children.some((c) => c.done)),
  };
}

/**
 * Niveaux où en est l'élève sur chaque chemin commencé (plusieurs à la fois : rien n'oblige à en
 * finir un avant d'ouvrir l'autre), et dans le tronc commun tant qu'il n'est pas validé.
 */
export function levelsInProgress(tree: PathTree): CourseLevel[] {
  const own = tree.levels.find((l) => !l.validated && !isFurther(l));
  if (own) return tree.started || tree.path.length === 0 ? [own] : [];
  return tree.children.flatMap(levelsInProgress);
}

/** Étapes du niveau pas encore écrites par l'IA. */
export function missingInLevel(level: Pick<CourseLevel, "lessons_total" | "lessons_generated">): number {
  return Math.max(0, level.lessons_total - level.lessons_generated);
}

export function allLessons(course: Pick<Course, "levels">): LessonSummary[] {
  return course.levels.flatMap((lv) => lv.modules.flatMap((m) => m.lessons));
}

/**
 * Faut-il relire le cours ? Tant que l'IA prépare le plan du cours ou d'un niveau, ou écrit
 * du contenu.
 */
export function courseBusy(course: Pick<Course, "status" | "generating" | "levels">): boolean {
  return (
    course.status === "planning" ||
    course.generating ||
    course.levels.some((l) => l.status === "planning" || l.generating) ||
    allLessons(course).some((l) => l.generating)
  );
}

/** Découpe les modules d'un niveau : résumé express, modules de leçons, examen. */
export function splitModules(level: Pick<CourseLevel, "modules">) {
  return {
    recap: level.modules.find((m) => m.kind === "recap") ?? null,
    modules: level.modules.filter((m) => m.kind === "module"),
    exam: level.modules.find((m) => m.kind === "exam") ?? null,
  };
}

export type Branch = { name: string; modules: CourseModule[] };

/** Modules d'un niveau : tronc commun, puis branches (une colonne par spécialisation). */
export function splitBranches(modules: CourseModule[]): { trunk: CourseModule[]; branches: Branch[] } {
  const trunk: CourseModule[] = [];
  const branches: Branch[] = [];
  for (const m of modules) {
    if (!m.branch) {
      trunk.push(m);
      continue;
    }
    const found = branches.find((b) => b.name === m.branch);
    if (found) found.modules.push(m);
    else branches.push({ name: m.branch, modules: [m] });
  }
  return { trunk, branches };
}

/** État d'un niveau sur le chemin du cours : validé, en cours, prêt, ou pas encore préparé. */
export function levelNodeState(level: CourseLevel, current: CourseLevel[]): NodeState {
  if (level.validated) return "done";
  if (current.some((l) => l.id === level.id)) return "now";
  // Un chapitre « pour aller plus loin » à préparer s'ouvre : sa page propose de le préparer.
  if (level.status === "ready" || level.status === "todo") return "open";
  return "lock";
}
