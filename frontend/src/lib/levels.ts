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

/**
 * Premier niveau pas encore validé (celui où en est l'élève), ou null si tout est validé. Parcours
 * qui se sépare : dans le tronc commun, puis sur le chemin commencé (null s'il reste à choisir).
 */
export function currentLevel(levels: CourseLevel[], chosenPath?: string | null): CourseLevel | null {
  return (
    levels.find((l) => !l.validated && !isFurther(l) && (!l.path || l.path === (chosenPath ?? null))) ?? null
  );
}

/**
 * Le niveau demandé, avec ses voisins dans l'ordre du parcours. Parcours qui se sépare : on reste
 * dans le tronc commun et le chemin du niveau ; `fork` : dernier niveau du tronc commun, la suite
 * est un chemin à choisir.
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
  const route = levels.filter((l) => !l.path || l.path === level.path);
  const index = route.indexOf(level);
  const next = route[index + 1] ?? null;
  return {
    level,
    index,
    total: route.length,
    previous: route[index - 1] ?? null,
    next,
    fork: !level.path && next === null && levels.some((l) => l.path),
  };
}

export type CoursePath = { name: string; levels: CourseLevel[] };

/** Niveaux d'un parcours : le tronc commun, puis ses chemins (aucun : tout est dans le tronc). */
export function splitPaths(levels: CourseLevel[]): { trunk: CourseLevel[]; paths: CoursePath[] } {
  const trunk = levels.filter((l) => !l.path);
  const paths: CoursePath[] = [];
  for (const level of levels) {
    if (!level.path) continue;
    const found = paths.find((p) => p.name === level.path);
    if (found) found.levels.push(level);
    else paths.push({ name: level.path, levels: [level] });
  }
  return { trunk, paths };
}

/** Étapes du niveau pas encore écrites par l'IA. */
export function missingInLevel(level: Pick<CourseLevel, "lessons_total" | "lessons_generated">): number {
  return Math.max(0, level.lessons_total - level.lessons_generated);
}

function allLessons(course: Pick<Course, "levels">): LessonSummary[] {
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
export function levelNodeState(level: CourseLevel, current: CourseLevel | null): NodeState {
  if (level.validated) return "done";
  if (current?.id === level.id) return "now";
  // Un chapitre « pour aller plus loin » à préparer s'ouvre : sa page propose de le préparer.
  if (level.status === "ready" || level.status === "todo") return "open";
  return "lock";
}
