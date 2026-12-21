"use client";

import Link from "next/link";
import { useCallback } from "react";
import { api } from "@/lib/api";
import { homeStats } from "@/lib/home";
import { revisionRows } from "@/lib/revisions";
import { useResource } from "@/lib/useResource";
import { CourseRow } from "./CourseRow";
import { ErrorBox } from "./ErrorBox";

/** Entrée « Parcours » du menu : tous les cours et parcours, chacun avec ses erreurs à réviser
 * (l'accueil n'en montre que quelques-uns). */
export function CoursesView() {
  const { data, error, reload } = useResource(
    useCallback(() => Promise.all([api.listCourses(), api.getMistakes()]), []),
  );
  if (error) return <ErrorBox message={error} onRetry={reload} />;
  if (!data) return <p className="text-zinc-500">Chargement…</p>;
  const [courses, book] = data;
  const stats = homeStats(courses);
  // Ordre de création, le plus récent d'abord ; le nombre d'erreurs à réviser sur chaque ligne.
  const due = new Map(revisionRows(courses, book).map((r) => [r.course.id, r.due]));
  const sorted = [...courses].sort((a, b) => b.created_at.localeCompare(a.created_at));
  const totalDue = book.due.length;

  return (
    <>
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div className="grid gap-1">
          <p className="eyebrow">Tout ce que tu apprends</p>
          <h1 className="text-4xl font-bold">Mes parcours</h1>
          <p className="text-zinc-500">
            {stats.courses} cours
            {stats.lessonsTotal > 0 && ` · ${stats.lessonsCompleted}/${stats.lessonsTotal} étapes`}
            {totalDue > 0 && ` · ${totalDue} erreur${totalDue > 1 ? "s" : ""} à réviser`}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {totalDue > 0 && (
            <Link href="/revisions" className="btn btn-ghost">
              🔁 Réviser mes erreurs
            </Link>
          )}
          <Link href="/nouveau" className="btn btn-rust">
            + Nouveau cours
          </Link>
        </div>
      </header>
      {sorted.length === 0 ? (
        <p className="card text-zinc-500">
          Aucun cours pour l&apos;instant. <Link href="/nouveau">Crée ton premier cours</Link>.
        </p>
      ) : (
        <ul className="grid gap-3 md:grid-cols-2" aria-label="Mes parcours">
          {sorted.map((c) => (
            <CourseRow key={c.id} course={c} due={due.get(c.id) ?? 0} compact />
          ))}
        </ul>
      )}
    </>
  );
}
