import type { CourseSummary, Mistake, MistakeBook } from "./api";

/** Un cours dans la liste « Révisions » : ses erreurs à revoir aujourd'hui et plus tard. */
export type RevisionRow = { course: CourseSummary; due: number; later: number };

/** Erreurs à revoir aujourd'hui, de tous les cours ou d'un seul. */
export function dueMistakes(book: MistakeBook, courseId?: number): Mistake[] {
  return book.due.filter((m) => courseId === undefined || m.course_id === courseId);
}

/** Erreurs à revoir aujourd'hui dans une liste de cours (les cours seuls, ou les parcours seuls). */
export function dueMistakesIn(book: MistakeBook, courses: CourseSummary[]): Mistake[] {
  const ids = new Set(courses.map((c) => c.id));
  return book.due.filter((m) => ids.has(m.course_id));
}

/** Les cours donnés, ceux qui ont le plus à revoir d'abord. */
export function revisionRows(courses: CourseSummary[], book: MistakeBook): RevisionRow[] {
  const count = (list: Mistake[], id: number) => list.filter((m) => m.course_id === id).length;
  return courses
    .map((course) => ({ course, due: count(book.due, course.id), later: count(book.later, course.id) }))
    .sort((a, b) => b.due - a.due || b.later - a.later || a.course.title.localeCompare(b.course.title, "fr"));
}

/** « 3 à réviser », « rien à réviser » : ce qu'affiche la ligne d'un cours. */
export function dueText(due: number): string {
  return due === 0 ? "Rien à réviser aujourd'hui" : `${due} à réviser`;
}

export type MistakeTab = "due" | "later" | "fixed";

/** Onglet ouvert en arrivant sur le carnet : « Plus tard » si on vient d'un cours qui n'a rien
 * à revoir aujourd'hui mais a des erreurs programmées. */
export function firstTab(book: MistakeBook, courseId: number): MistakeTab {
  const has = (list: Mistake[]) => list.some((m) => m.course_id === courseId);
  return !has(book.due) && has(book.later) ? "later" : "due";
}
