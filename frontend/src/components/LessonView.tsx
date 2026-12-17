"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useState } from "react";
import { api, type Lesson } from "@/lib/api";
import { usePolling, useResource } from "@/lib/useResource";
import { buttonClass } from "./blocks/Feedback";
import { ErrorBox } from "./ErrorBox";
import { LessonPlayer } from "./LessonPlayer";
import { ReviewPanel } from "./ReviewPanel";
import { SourcesList } from "./SourcesList";
import { TutorPanel } from "./TutorPanel";

const KIND_LABELS = { lesson: null, test: "📝 Test de module", exam: "🎓 Examen final" } as const;

export function LessonView() {
  const { id } = useParams<{ id: string }>();
  const [attempt, setAttempt] = useState(0);
  const [actionError, setActionError] = useState<string | null>(null);

  // Charge la leçon et, si elle n'a pas encore de contenu, lance son écriture par l'IA (en
  // arrière-plan : la page suit l'avancement). Pas de relance automatique après une erreur.
  const fetcher = useCallback(async () => {
    const lesson = await api.getLesson(Number(id));
    // Seul l'auteur fait écrire ses leçons (avec ses clés d'IA).
    const waiting = lesson.locked || lesson.generating || lesson.generation_error;
    if (lesson.role !== "owner" || lesson.blocks !== null || waiting) return lesson;
    return api.generateLesson(lesson.id);
  }, [id]);
  const { data: lesson, error: loadError, reload, setData } = useResource(fetcher);
  usePolling(Boolean(lesson?.generating || lesson?.reviewing), reload);
  const error = loadError ?? actionError;

  const start = async (force: boolean) => {
    if (!lesson) return;
    if (force && !window.confirm("Régénérer avec l'IA ? Le contenu actuel sera remplacé.")) return;
    setActionError(null);
    try {
      setData(await api.generateLesson(lesson.id, force));
      setAttempt((a) => a + 1);
    } catch (e) {
      setActionError(e instanceof Error ? e.message : String(e));
    }
  };

  // Une réécriture relance la génération : le lecteur de leçon repart de zéro.
  const afterReviewAction = (next: Lesson) => {
    setData(next);
    if (next.generating) setAttempt((a) => a + 1);
  };

  if (!lesson)
    return error ? (
      <ErrorBox message={error} onRetry={reload} />
    ) : (
      <p className="text-zinc-500">Chargement…</p>
    );

  const kindLabel = KIND_LABELS[lesson.kind];
  const noun = lesson.kind === "lesson" ? "ta leçon" : lesson.kind === "test" ? "ton test" : "ton examen";

  return (
    <>
      <header className="grid gap-1">
        <Link href={`/courses/${lesson.course_id}`} className="text-sm text-indigo-600 hover:underline">
          ← {lesson.course_title}
        </Link>
        <p className="text-sm text-zinc-500">{kindLabel ?? lesson.module_title}</p>
        <h1 className="text-3xl font-bold tracking-tight">
          {lesson.title} {lesson.completed && <span title="Déjà terminé">✅</span>}
        </h1>
        {lesson.kind !== "lesson" && lesson.completed && (
          <p className="text-sm">
            Dernier score : {lesson.score_correct}/{lesson.score_total} ·{" "}
            {lesson.passed ? "réussi ✅" : "à retenter (70 % requis)"}
          </p>
        )}
      </header>

      {lesson.locked && (
        <div className="rounded-xl border border-zinc-200 p-6 text-center dark:border-zinc-800">
          <p className="text-lg">
            🔒 L&apos;examen final s&apos;ouvre quand toutes les leçons et tous les tests sont faits.
          </p>
          <Link href={`/courses/${lesson.course_id}`} className={`${buttonClass} mt-3 inline-block`}>
            Voir ce qu&apos;il reste
          </Link>
        </div>
      )}

      {lesson.generating && (
        <div
          role="status"
          className="grid gap-2 rounded-xl border border-dashed border-indigo-300 p-6 text-center dark:border-indigo-800"
        >
          <p className="text-lg">✨ L&apos;IA écrit {noun}…</p>
          <p className="text-sm text-zinc-500">
            Ça peut prendre une à deux minutes. Tu peux quitter la page, ça continue sans toi.
          </p>
        </div>
      )}

      {lesson.role !== "owner" && !lesson.blocks && !lesson.locked && (
        <p className="rounded-xl border border-zinc-200 p-6 text-center dark:border-zinc-800">
          L&apos;auteur du cours n&apos;a pas encore fait écrire cette étape.
        </p>
      )}

      {lesson.role === "owner" && !lesson.generating && lesson.generation_error && (
        <div className="grid gap-3">
          <ErrorBox message={`L'écriture a échoué : ${lesson.generation_error}`} />
          <button
            type="button"
            className={`${buttonClass} w-fit`}
            onClick={() => start(lesson.blocks !== null)}
          >
            Réessayer
          </button>
        </div>
      )}

      {error && <ErrorBox message={error} />}

      {lesson.blocks && !lesson.generating && (
        <>
          <LessonPlayer key={`${lesson.id}-${attempt}`} lesson={lesson} onCompleted={setData} />
          {lesson.sources.length > 0 && (
            <details className="text-sm">
              <summary className="cursor-pointer text-zinc-500">
                📚 Écrit à partir de tes documents ({lesson.sources.length} extraits)
              </summary>
              <div className="mt-2">
                <SourcesList sources={lesson.sources.map((s, i) => ({ ...s, ref: i + 1 }))} numbered />
              </div>
            </details>
          )}
          {lesson.generated_by && <p className="text-xs text-zinc-500">Écrit par {lesson.generated_by}</p>}
          <footer className="flex flex-wrap items-center gap-4 border-t border-zinc-200 pt-4 text-sm dark:border-zinc-800">
            {lesson.previous_lesson_id && (
              <Link
                href={`/lessons/${lesson.previous_lesson_id}`}
                className="text-indigo-600 hover:underline"
              >
                ← Précédent
              </Link>
            )}
            <button
              type="button"
              className="ml-auto text-zinc-500 hover:underline"
              onClick={() => start(true)}
            >
              {lesson.kind === "lesson" ? "Régénérer la leçon" : "Nouvelles questions"}
            </button>
            {lesson.next_lesson_id && (
              <Link href={`/lessons/${lesson.next_lesson_id}`} className={buttonClass}>
                Suivant →
              </Link>
            )}
          </footer>
          {lesson.role === "owner" && <ReviewPanel lesson={lesson} onChange={afterReviewAction} />}
          {lesson.kind === "lesson" && <TutorPanel lessonId={lesson.id} />}
        </>
      )}
    </>
  );
}
