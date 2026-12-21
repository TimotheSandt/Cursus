import { useEffect, useSyncExternalStore } from "react";
import type { CourseFormat } from "./api";
import { isChapters } from "./courseFormat";

/**
 * Entrée du menu allumée sur les pages d'un cours (`/courses/12/…`) : « Révisions » pour un cours
 * ou un examen, « Parcours » pour un parcours. Le chemin ne dit pas la forme du cours : la page qui
 * a chargé le cours la donne ici (`useCourseNav`), et le menu la lit (`useCourseNavEntry`).
 */
export type CourseNav = { courseId: number; href: "/parcours" | "/revisions" };

let current: CourseNav | null = null;
const listeners = new Set<() => void>();

function set(next: CourseNav | null) {
  if (next?.courseId === current?.courseId && next?.href === current?.href) return;
  current = next;
  listeners.forEach((l) => l());
}

function subscribe(l: () => void) {
  listeners.add(l);
  return () => listeners.delete(l);
}

/** Entrée du menu d'un cours selon sa forme. */
export function courseNavHref(format: CourseFormat): CourseNav["href"] {
  return isChapters(format) ? "/revisions" : "/parcours";
}

/** À appeler par une page qui a chargé un cours (rien tant qu'il n'est pas chargé). */
export function useCourseNav(course: { id: number; format: CourseFormat } | null | undefined) {
  const id = course?.id;
  const href = course ? courseNavHref(course.format) : null;
  useEffect(() => {
    if (id === undefined || href === null) return;
    set({ courseId: id, href });
  }, [id, href]);
}

/** Ce que le menu lit. */
export function useCourseNavEntry(): CourseNav | null {
  return useSyncExternalStore(
    subscribe,
    () => current,
    () => null,
  );
}
