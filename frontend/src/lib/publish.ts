import type { Course } from "./api";
import { canWrite } from "./coauthors";

/**
 * Pourquoi l'auteur ne peut pas encore publier son cours (null : il peut demander la
 * publication ; le serveur vérifie encore le sujet et les informations personnelles).
 */
export function publishBlocker(
  course: Pick<Course, "status" | "lessons_generated" | "lessons_total" | "author_steps_left">,
): string | null {
  if (course.status !== "ready" || course.lessons_generated < course.lessons_total) {
    return "Génère d'abord tout le cours.";
  }
  const left = course.author_steps_left ?? 0;
  if (left > 0) {
    return `Fais d'abord tout ton cours : il te reste ${left} étape${left > 1 ? "s" : ""} (leçons, tests et examens de chaque branche).`;
  }
  return null;
}

/** On régénère un cours seulement avant de le publier, et quand rien ne tourne. */
export function canRegenerate(
  course: Pick<Course, "role" | "visibility" | "status" | "generating">,
): boolean {
  return (
    canWrite(course.role) &&
    course.visibility === "private" &&
    course.status === "ready" &&
    !course.generating
  );
}
