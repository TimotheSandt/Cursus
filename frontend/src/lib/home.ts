import type { CourseSummary } from "./api";
import { isChapters } from "./courseFormat";

/**
 * Parcours à reprendre sur l'accueil : d'abord un parcours commencé, sinon le premier qui a une
 * étape à faire. null si aucun n'a d'étape à faire. Un cours (en chapitres) n'a rien d'écrit à
 * l'avance : il se révise avec l'assistant, depuis sa page.
 */
export function resumeCourse(courses: CourseSummary[]): CourseSummary | null {
  const open = courses.filter(
    (c) => c.status === "ready" && c.next_lesson_id !== null && !isChapters(c.format),
  );
  return open.find((c) => c.lessons_completed > 0) ?? open[0] ?? null;
}

/** Chiffres de progression de l'accueil, calculés à partir des cours de l'élève. */
export function homeStats(courses: CourseSummary[]) {
  // Étapes et niveaux : ceux des parcours (un cours n'en a pas, il se révise).
  const paths = courses.filter((c) => !isChapters(c.format));
  const sum = (f: (c: CourseSummary) => number) => paths.reduce((n, c) => n + f(c), 0);
  return {
    courses: courses.length,
    inProgress: courses.filter((c) => c.lessons_completed > 0 && c.next_lesson_id !== null).length,
    lessonsCompleted: sum((c) => c.lessons_completed),
    lessonsTotal: sum((c) => c.lessons_total),
    levelsValidated: sum((c) => c.levels_validated),
    levelsTotal: sum((c) => c.levels_total),
  };
}
