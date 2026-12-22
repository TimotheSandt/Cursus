"use client";

import Link from "next/link";
import { useCallback, useState } from "react";
import { api, type Mistake } from "@/lib/api";
import { isChapters } from "@/lib/courseFormat";
import { homeStats } from "@/lib/home";
import { dueMistakesIn, revisionRows } from "@/lib/revisions";
import { useResource } from "@/lib/useResource";
import { CourseRow } from "./CourseRow";
import { ErrorBox } from "./ErrorBox";
import { ReviewSession } from "./MistakeReview";

/** Entrée « Parcours » du menu : les parcours seulement (les cours et examens sont dans
 * « Révisions »), chacun avec ses erreurs à réviser, et toutes les revoir d'un coup. */
export function CoursesView() {
  const { data, error, reload } = useResource(
    useCallback(() => Promise.all([api.listCourses(), api.getMistakes()]), []),
  );
  const [session, setSession] = useState<Mistake[] | null>(null);
  if (error) return <ErrorBox message={error} onRetry={reload} />;
  if (!data) return <p className="text-zinc-500">Chargement…</p>;
  if (session)
    return (
      <ReviewSession
        mistakes={session}
        onDone={() => {
          setSession(null);
          reload();
        }}
      />
    );
  const paths = data[0].filter((c) => !isChapters(c.format));
  const book = data[1];
  const stats = homeStats(paths);
  // Ordre de création, le plus récent d'abord ; le nombre d'erreurs à réviser sur chaque ligne.
  const due = new Map(revisionRows(paths, book).map((r) => [r.course.id, r.due]));
  const sorted = [...paths].sort((a, b) => b.created_at.localeCompare(a.created_at));
  const all = dueMistakesIn(book, paths);

  return (
    <>
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div className="grid gap-1">
          <p className="eyebrow">Apprendre pas à pas</p>
          <h1 className="text-4xl font-bold">Mes parcours</h1>
          <p className="text-zinc-500">
            {stats.courses} parcours
            {stats.lessonsTotal > 0 && ` · ${stats.lessonsCompleted}/${stats.lessonsTotal} étapes`}
            {all.length > 0 && ` · ${all.length} erreur${all.length > 1 ? "s" : ""} à réviser`}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {all.length > 0 && (
            <button type="button" className="btn btn-ghost" onClick={() => setSession(all)}>
              🔁 Tout réviser ({all.length})
            </button>
          )}
          <Link href="/nouveau" className="btn btn-rust">
            + Nouveau parcours
          </Link>
        </div>
      </header>
      {sorted.length === 0 ? (
        <p className="card text-zinc-500">
          Aucun parcours pour l&apos;instant (les cours et examens sont dans{" "}
          <Link href="/revisions">Révisions</Link>). <Link href="/nouveau">Crée ton premier parcours</Link>.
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
