"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useState } from "react";
import { api } from "@/lib/api";
import { useResource } from "@/lib/useResource";
import { buttonClass } from "./blocks/Feedback";
import { ErrorBox } from "./ErrorBox";
import { LessonPlayer } from "./LessonPlayer";
import { SourcesList } from "./SourcesList";
import { TutorPanel } from "./TutorPanel";

export function LessonView() {
  const { id } = useParams<{ id: string }>();
  const [generating, setGenerating] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [regenError, setRegenError] = useState<string | null>(null);

  // Charge la leçon et, si elle n'a pas encore de contenu, la fait générer par l'IA.
  const fetcher = useCallback(async () => {
    const lesson = await api.getLesson(Number(id));
    if (lesson.blocks !== null) return lesson;
    setGenerating(true);
    try {
      return await api.generateLesson(lesson.id);
    } finally {
      setGenerating(false);
    }
  }, [id]);
  const { data: lesson, error: loadError, reload, setData } = useResource(fetcher);
  const error = loadError ?? regenError;

  const regenerate = async () => {
    if (!lesson || !window.confirm("Régénérer cette leçon avec l'IA ? Le contenu actuel sera remplacé."))
      return;
    setRegenError(null);
    setGenerating(true);
    try {
      setData(await api.generateLesson(lesson.id, true));
      setAttempt((a) => a + 1);
    } catch (e) {
      setRegenError(e instanceof Error ? e.message : String(e));
    } finally {
      setGenerating(false);
    }
  };

  if (generating) {
    return (
      <div className="grid gap-2 rounded-xl border border-dashed border-indigo-300 p-6 text-center dark:border-indigo-800">
        <p className="text-lg">✨ L&apos;IA écrit ta leçon…</p>
        <p className="text-sm text-zinc-500">
          Graphiques, exercices et explications arrivent dans un instant.
        </p>
      </div>
    );
  }
  if (!lesson)
    return error ? (
      <ErrorBox message={error} onRetry={reload} />
    ) : (
      <p className="text-zinc-500">Chargement…</p>
    );

  return (
    <>
      <header className="grid gap-1">
        <Link href={`/courses/${lesson.course_id}`} className="text-sm text-indigo-600 hover:underline">
          ← {lesson.course_title}
        </Link>
        <p className="text-sm text-zinc-500">{lesson.module_title}</p>
        <h1 className="text-3xl font-bold tracking-tight">
          {lesson.title} {lesson.completed && <span title="Leçon déjà terminée">✅</span>}
        </h1>
      </header>

      {error && <ErrorBox message={error} />}

      {lesson.blocks && (
        <>
          <LessonPlayer key={`${lesson.id}-${attempt}`} lesson={lesson} onCompleted={setData} />
          {lesson.sources.length > 0 && (
            <details className="text-sm">
              <summary className="cursor-pointer text-zinc-500">
                📚 Leçon écrite à partir de tes documents ({lesson.sources.length} extraits)
              </summary>
              <div className="mt-2">
                <SourcesList sources={lesson.sources.map((s, i) => ({ ...s, ref: i + 1 }))} numbered />
              </div>
            </details>
          )}
          <footer className="flex flex-wrap items-center gap-4 border-t border-zinc-200 pt-4 text-sm dark:border-zinc-800">
            {lesson.previous_lesson_id && (
              <Link
                href={`/lessons/${lesson.previous_lesson_id}`}
                className="text-indigo-600 hover:underline"
              >
                ← Leçon précédente
              </Link>
            )}
            <button type="button" className="ml-auto text-zinc-500 hover:underline" onClick={regenerate}>
              Régénérer la leçon
            </button>
            {lesson.next_lesson_id && (
              <Link href={`/lessons/${lesson.next_lesson_id}`} className={buttonClass}>
                Leçon suivante →
              </Link>
            )}
          </footer>
          <TutorPanel lessonId={lesson.id} />
        </>
      )}
    </>
  );
}
