import type { Course, CourseModule } from "./api";

/** Parties (modules de leçons) qu'on peut garder en réorientant le cours, niveau par niveau. */
export function keepableParts(course: Pick<Course, "levels">): { level: string; modules: CourseModule[] }[] {
  return course.levels
    .map((lv) => ({ level: lv.title, modules: lv.modules.filter((m) => m.kind === "module") }))
    .filter((group) => group.modules.length > 0);
}

/** Étapes faites qui seront perdues : toutes celles hors des parties gardées. */
export function lostSteps(course: Pick<Course, "levels">, keep: ReadonlySet<number>): number {
  return course.levels
    .flatMap((lv) => lv.modules)
    .filter((m) => !keep.has(m.id))
    .reduce((n, m) => n + m.lessons.filter((le) => le.completed).length, 0);
}
