"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useState } from "react";
import { api, LEVEL_LABELS } from "@/lib/api";
import { courseBusy, findLevel, missingInLevel, splitModules, validatedLabel } from "@/lib/levels";
import { stepStatus } from "@/lib/steps";
import { usePolling, useResource } from "@/lib/useResource";
import { buttonClass } from "./blocks/Feedback";
import { ErrorBox } from "./ErrorBox";
import { StepList } from "./StepList";

/** Page d'un niveau : un cours complet (résumé express, modules, examen du niveau). */
export function LevelView() {
  const { id, levelId } = useParams<{ id: string; levelId: string }>();
  const {
    data: course,
    error: loadError,
    reload: load,
    setData,
  } = useResource(useCallback(() => api.getCourse(Number(id)), [id]));
  const [actionError, setError] = useState<string | null>(null);
  usePolling(course !== null && courseBusy(course), load);
  const error = loadError ?? actionError;

  if (!course)
    return error ? <ErrorBox message={error} onRetry={load} /> : <p className="text-zinc-500">Chargement…</p>;

  const back = (
    <Link href={`/courses/${course.id}`} className="text-sm text-indigo-600 hover:underline">
      ← {course.title || course.topic}
    </Link>
  );
  const found = findLevel(course.levels, Number(levelId));
  if (!found) {
    return (
      <div className="grid gap-3">
        {back}
        {course.status === "planning" ? (
          <p className="text-zinc-500">✨ L&apos;IA prépare les niveaux du cours…</p>
        ) : (
          <ErrorBox message="Ce niveau n'existe pas (ou plus) dans ce cours." />
        )}
      </div>
    );
  }

  const { level, index, previous, next } = found;
  const owner = course.role === "owner";
  const missing = missingInLevel(level);
  const validated = validatedLabel(level);
  const { recap, modules, exam } = splitModules(level);
  const recapLesson = recap?.lessons.find((l) => l.id === level.recap_lesson_id) ?? recap?.lessons[0] ?? null;
  const recapNote = recapLesson ? stepStatus(recapLesson, course.role).note : null;
  const pct = level.lessons_total ? Math.round((level.lessons_generated / level.lessons_total) * 100) : 0;

  const generate = async () => {
    setError(null);
    try {
      setData(await api.generateLevel(course.id, level.id));
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  };

  const refreshError = loadError && (
    <ErrorBox message={`Impossible de mettre à jour la page : ${loadError}`} onRetry={load} />
  );

  return (
    <>
      <header className="grid gap-2">
        <nav aria-label="Fil d'Ariane" className="text-sm">
          {back}
        </nav>
        <p className="flex flex-wrap items-center gap-2 text-sm text-zinc-500">
          <span className="font-semibold">
            Niveau {index + 1} sur {course.levels.length}
          </span>
          <span className="rounded-full bg-zinc-100 px-2 py-0.5 text-xs text-zinc-700 dark:bg-zinc-800 dark:text-zinc-300">
            {LEVEL_LABELS[level.level]}
          </span>
          {validated && (
            <span className="rounded-full bg-emerald-100 px-2 py-0.5 text-xs font-medium text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300">
              {validated}
            </span>
          )}
          {level.status === "ready" && (
            <span>
              · {level.lessons_completed}/{level.lessons_total} étapes terminées
            </span>
          )}
        </p>
        <h1 className="text-3xl font-bold tracking-tight">{level.title}</h1>
        {level.description && <p className="text-zinc-600 dark:text-zinc-400">{level.description}</p>}
        {level.notions.length > 0 && (
          <div className="text-sm">
            <p className="text-zinc-500">Notions clés :</p>
            <ul className="mt-1 flex flex-wrap gap-1.5 text-xs">
              {level.notions.map((n) => (
                <li
                  key={n}
                  className="rounded-full border border-zinc-300 px-2 py-0.5 text-zinc-600 dark:border-zinc-700 dark:text-zinc-400"
                >
                  {n}
                </li>
              ))}
            </ul>
          </div>
        )}
        <div className="mt-2 flex flex-wrap items-center gap-3">
          {level.next_lesson_id && !level.validated && (
            <Link href={`/lessons/${level.next_lesson_id}`} className={buttonClass}>
              {level.lessons_completed ? "Reprendre ce niveau" : "Commencer ce niveau"}
            </Link>
          )}
          {owner && level.status === "ready" && missing > 0 && (
            <button
              type="button"
              onClick={generate}
              disabled={level.generating || course.generating}
              className="rounded-lg px-4 py-2 font-medium text-indigo-600 hover:underline disabled:opacity-50 disabled:hover:no-underline"
            >
              Générer tout ce niveau
            </button>
          )}
        </div>
        {level.generating && (
          <div className="grid gap-1 text-sm" role="status">
            <p>
              ✨ Génération du niveau : {level.lessons_generated}/{level.lessons_total} étapes écrites
            </p>
            <div className="h-1.5 overflow-hidden rounded-full bg-zinc-200 dark:bg-zinc-800">
              <div className="h-full bg-indigo-600 transition-all" style={{ width: `${pct}%` }} />
            </div>
          </div>
        )}
        {actionError && <ErrorBox message={actionError} />}
        {refreshError}
      </header>

      {level.status === "planning" && (
        <div
          role="status"
          className="grid gap-2 rounded-xl border border-dashed border-indigo-300 p-6 text-center dark:border-indigo-800"
        >
          <p className="text-lg">✨ L&apos;IA prépare le plan de ce niveau…</p>
          <p className="text-sm text-zinc-500">
            Ça prend en général une à deux minutes. Tu peux quitter la page, ça continue sans toi.
          </p>
        </div>
      )}

      {level.status === "failed" && (
        <div className="grid gap-3">
          <ErrorBox
            message={`La préparation de ce niveau a échoué${owner ? ` : ${level.error ?? "erreur inconnue"}` : "."}`}
          />
          {owner && (
            <button
              type="button"
              className={`${buttonClass} w-fit`}
              onClick={generate}
              disabled={course.generating}
            >
              Relancer
            </button>
          )}
        </div>
      )}

      {level.status === "ready" && (
        <>
          <section
            aria-labelledby="resume-express"
            className="grid gap-2 rounded-xl border-2 border-amber-300 bg-amber-50 p-5 dark:border-amber-800 dark:bg-amber-950"
          >
            <h2 id="resume-express" className="text-lg font-semibold">
              ⚡ Résumé express
            </h2>
            <p className="text-sm">
              Tu connais déjà ce niveau ? Fais la fiche de rappel et le petit test : réussi (70 %), il valide
              le niveau.
            </p>
            {recapLesson ? (
              <div className="flex flex-wrap items-center gap-3">
                <Link href={`/lessons/${recapLesson.id}`} className={`${buttonClass} w-fit`}>
                  {recapLesson.completed ? "Revoir le résumé express" : "Faire le résumé express"}
                </Link>
                {recapNote && (
                  <span className="text-sm italic text-zinc-600 dark:text-zinc-400">{recapNote}</span>
                )}
              </div>
            ) : (
              <p className="text-sm text-zinc-500">Pas encore de résumé express pour ce niveau.</p>
            )}
          </section>

          <ol className="grid gap-6">
            {modules.map((m, mi) => (
              <li key={m.id} className="rounded-xl border border-zinc-200 p-4 dark:border-zinc-800">
                <h2 className="text-lg font-semibold">
                  {mi + 1}. {m.title}
                </h2>
                <ul className="mt-1 list-disc pl-5 text-sm text-zinc-600 dark:text-zinc-400">
                  {m.objectives.map((o) => (
                    <li key={o}>{o}</li>
                  ))}
                </ul>
                <div className="mt-3">
                  <StepList lessons={m.lessons} role={course.role} />
                </div>
              </li>
            ))}
          </ol>

          {exam && (
            <section
              aria-labelledby="examen-niveau"
              className="rounded-xl border-2 border-indigo-200 p-4 dark:border-indigo-900"
            >
              <h2 id="examen-niveau" className="text-lg font-semibold">
                🎓 Examen du niveau
              </h2>
              <p className="text-sm text-zinc-600 dark:text-zinc-400">
                S&apos;ouvre quand toutes les leçons et tous les tests du niveau sont faits ; réussi, il
                valide le niveau.
              </p>
              <div className="mt-3">
                <StepList lessons={exam.lessons} role={course.role} />
              </div>
            </section>
          )}
        </>
      )}

      <nav
        aria-label="Autres niveaux"
        className="flex flex-wrap items-center gap-4 border-t border-zinc-200 pt-4 text-sm dark:border-zinc-800"
      >
        {previous && (
          <Link
            href={`/courses/${course.id}/niveaux/${previous.id}`}
            className="text-indigo-600 hover:underline"
          >
            ← Niveau précédent : {previous.title}
          </Link>
        )}
        {next && (
          <Link
            href={`/courses/${course.id}/niveaux/${next.id}`}
            className="ml-auto text-indigo-600 hover:underline"
          >
            Niveau suivant : {next.title} →
          </Link>
        )}
      </nav>
    </>
  );
}
