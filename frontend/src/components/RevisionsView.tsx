"use client";

import Link from "next/link";
import { useCallback, useState } from "react";
import { api, type Mistake } from "@/lib/api";
import { isChapters } from "@/lib/courseFormat";
import { dueMistakes, dueMistakesIn, dueText, revisionRows } from "@/lib/revisions";
import { useResource } from "@/lib/useResource";
import { ErrorBox } from "./ErrorBox";
import { ReviewSession } from "./MistakeReview";
import { RevisionTabs } from "./RevisionTabs";

/** Entrée « Révisions » du menu : chaque cours ou examen (jamais les parcours, qui sont dans
 * « Parcours ») avec ce qu'il reste à réviser (ses erreurs du jour), et tout réviser d'un coup. */
export function RevisionsView() {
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

  const courses = data[0].filter((c) => isChapters(c.format));
  const book = data[1];
  const all = dueMistakesIn(book, courses);
  const rows = revisionRows(courses, book);

  return (
    <>
      <RevisionTabs current="liste" />
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div className="grid gap-1">
          <p className="eyebrow">Revoir ce que tu as appris</p>
          <h1 className="text-4xl font-bold">Mes cours à réviser</h1>
          <p className="text-zinc-500">
            Les exercices ratés reviennent le lendemain, puis trois jours après, jusqu&apos;à ce qu&apos;ils
            soient justes deux fois de suite.
          </p>
        </div>
      </header>

      <section
        className={`card flex flex-wrap items-center gap-3 ${all.length ? "border-amber-300 bg-amber-50 dark:border-amber-800 dark:bg-amber-950/40" : ""}`}
        aria-label="Tout réviser"
      >
        <div className="grid flex-1 gap-0.5">
          <p className="font-semibold">{all.length ? "🔁 Tout réviser" : "✅ À jour"}</p>
          <p className="text-sm text-zinc-600 dark:text-zinc-400">
            {all.length
              ? `${dueText(all.length)}, tous cours et examens confondus.`
              : "Rien à réviser aujourd'hui, dans aucun cours ni examen."}
          </p>
        </div>
        {all.length > 0 ? (
          <button type="button" className="btn btn-rust" onClick={() => setSession(all)}>
            Tout réviser ({all.length})
          </button>
        ) : (
          // Rien à faire : pas de gros bouton éteint, mais les cartes de mémorisation à proposer.
          <Link href="/cartes" className="btn btn-ghost btn-sm">
            🃏 Mes cartes de mémorisation
          </Link>
        )}
      </section>

      {rows.length === 0 ? (
        <p className="card text-zinc-500">
          Aucun cours ni examen à réviser pour l&apos;instant (les parcours sont dans{" "}
          <Link href="/parcours">Parcours</Link>). <Link href="/nouveau">Crée un cours</Link> à partir de tes
          documents.
        </p>
      ) : (
        <ul className="grid gap-3" aria-label="Cours à réviser">
          {rows.map(({ course, due, later }) => (
            <li key={course.id} className="card flex flex-wrap items-center gap-3 !p-4">
              <div className="grid min-w-0 flex-1 gap-0.5">
                <p className="flex flex-wrap items-center gap-2">
                  <Link href={`/courses/${course.id}`} className="font-semibold text-indigo-600">
                    {course.title}
                  </Link>
                </p>
                <p className="text-sm text-zinc-500">
                  <span className={due ? "font-semibold text-[var(--rust)]" : ""}>{dueText(due)}</span>
                  {later > 0 && ` · ${later} plus tard`}
                </p>
              </div>
              {due > 0 && (
                <button
                  type="button"
                  className="btn btn-sm"
                  onClick={() => setSession(dueMistakes(book, course.id))}
                >
                  Réviser ({due})
                </button>
              )}
              {due + later > 0 && (
                <Link href={`/courses/${course.id}#erreurs`} className="btn btn-ghost btn-sm">
                  Voir les erreurs
                </Link>
              )}
              <Link href={`/courses/${course.id}/reviser`} className="btn btn-ghost btn-sm">
                🎓 Avec l&apos;assistant
              </Link>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
