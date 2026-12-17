"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useState } from "react";
import { api, type Lesson } from "@/lib/api";
import { displayedLesson } from "@/lib/profile";
import { usePolling, useResource } from "@/lib/useResource";
import { buttonClass } from "./blocks/Feedback";
import { ErrorBox } from "./ErrorBox";
import { LessonPlayer } from "./LessonPlayer";
import { SourcesList } from "./SourcesList";
import { SuggestPanel } from "./SuggestPanel";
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
  usePolling(Boolean(lesson?.generating || lesson?.adaptation?.status === "running"), reload);
  // Version affichée quand une adaptation est prête : la sienne (par défaut) ou l'originale.
  const [showAdapted, setShowAdapted] = useState(true);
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
          {lesson.kind === "lesson" && (
            <AdaptPanel
              lesson={lesson}
              showAdapted={showAdapted}
              onToggle={() => {
                setShowAdapted((v) => !v);
                setAttempt((a) => a + 1);
              }}
              onChange={(next) => {
                setData(next);
                setShowAdapted(true);
                setAttempt((a) => a + 1);
              }}
            />
          )}
          <LessonPlayer
            key={`${lesson.id}-${attempt}-${showAdapted && lesson.adaptation?.status === "ready"}`}
            lesson={displayedLesson(lesson, showAdapted)}
            onCompleted={setData}
          />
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
          <SuggestPanel key={lesson.id} lessonId={lesson.id} compact />
          {lesson.kind === "lesson" && <TutorPanel lessonId={lesson.id} />}
        </>
      )}
    </>
  );
}

/** « Adapter pour moi » : l'IA réécrit la leçon selon le profil et la demande de l'élève. */
function AdaptPanel({
  lesson,
  showAdapted,
  onToggle,
  onChange,
}: {
  lesson: Lesson;
  showAdapted: boolean;
  onToggle: () => void;
  onChange: (lesson: Lesson) => void;
}) {
  const [open, setOpen] = useState(false);
  const [wish, setWish] = useState("");
  const [error, setError] = useState<string | null>(null);
  const adaptation = lesson.adaptation;

  const run = async (action: () => Promise<unknown>) => {
    setError(null);
    try {
      await action();
      onChange(await api.getLesson(lesson.id));
      setOpen(false);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  };

  return (
    <div className="grid gap-2 rounded-xl bg-indigo-50 p-3 text-sm dark:bg-indigo-950/40">
      <div className="flex flex-wrap items-center gap-3">
        {adaptation?.status === "running" ? (
          <span role="status">✨ L&apos;IA adapte cette leçon pour toi…</span>
        ) : adaptation?.status === "ready" ? (
          <>
            <span>{showAdapted ? "🎯 Version adaptée pour toi" : "📄 Version d'origine"}</span>
            <button type="button" className="text-indigo-600 hover:underline" onClick={onToggle}>
              {showAdapted ? "Voir l'original" : "Voir ma version"}
            </button>
          </>
        ) : (
          <span>🎯 Cette leçon ne te convient pas tout à fait ?</span>
        )}
        {adaptation?.status !== "running" && (
          <span className="ml-auto flex gap-3">
            <button
              type="button"
              className="font-medium text-indigo-600 hover:underline"
              onClick={() => setOpen((o) => !o)}
            >
              {adaptation ? "Réadapter" : "Adapter pour moi"}
            </button>
            {adaptation && (
              <button
                type="button"
                className="text-zinc-500 hover:underline"
                onClick={() => run(() => api.removeAdaptation(lesson.id))}
              >
                Revenir à l&apos;original
              </button>
            )}
          </span>
        )}
      </div>
      {adaptation?.status === "failed" && (
        <p className="text-red-600">L&apos;adaptation a échoué : {adaptation.error}</p>
      )}
      {open && (
        <form
          className="grid gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            void run(() => api.adaptLesson(lesson.id, wish.trim()));
          }}
        >
          <label className="grid gap-1">
            <span className="text-zinc-600 dark:text-zinc-400">
              L&apos;IA tient compte de ton profil (préférences, ce que tu sais). Une demande en plus ?
            </span>
            <input
              value={wish}
              onChange={(e) => setWish(e.target.value)}
              maxLength={1000}
              placeholder="Ex. : plus simple, avec des exemples de cuisine"
              className="rounded-lg border-2 border-zinc-300 bg-white px-3 py-2 dark:border-zinc-700 dark:bg-zinc-950"
            />
          </label>
          <button type="submit" className={`${buttonClass} w-fit`}>
            Adapter la leçon
          </button>
        </form>
      )}
      {error && <p className="text-red-600">{error}</p>}
    </div>
  );
}
