import type { CourseSummary } from "./api";

/**
 * Cours à reprendre sur l'accueil : d'abord un cours commencé, sinon le premier qui a une étape
 * à faire. null si aucun cours n'a d'étape à faire.
 */
export function resumeCourse(courses: CourseSummary[]): CourseSummary | null {
  const open = courses.filter((c) => c.status === "ready" && c.next_lesson_id !== null);
  return open.find((c) => c.lessons_completed > 0) ?? open[0] ?? null;
}

/** Chiffres de progression de l'accueil, calculés à partir des cours de l'élève. */
export function homeStats(courses: CourseSummary[]) {
  const sum = (f: (c: CourseSummary) => number) => courses.reduce((n, c) => n + f(c), 0);
  return {
    courses: courses.length,
    inProgress: courses.filter((c) => c.lessons_completed > 0 && c.next_lesson_id !== null).length,
    lessonsCompleted: sum((c) => c.lessons_completed),
    lessonsTotal: sum((c) => c.lessons_total),
    levelsValidated: sum((c) => c.levels_validated),
    levelsTotal: sum((c) => c.levels_total),
  };
}
