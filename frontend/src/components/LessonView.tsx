"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { type ReactNode, useCallback, useEffect, useState } from "react";
import { api, type Lesson, type Suggestion } from "@/lib/api";
import { canWrite } from "@/lib/coauthors";

import { KIND_LABELS } from "@/lib/levels";
import { APPLY_LABELS, displayedLesson } from "@/lib/profile";
import { moduleProgress, nextStepLabel } from "@/lib/steps";
import { usePolling, useResource } from "@/lib/useResource";
import { buttonClass } from "./blocks/Feedback";
import { ClaudePanel } from "./ClaudePanel";
import { CopyButton } from "./CopyButton";
import { rewriteMessage } from "@/lib/claudeApp";
import { AssistantDock } from "./AssistantDock";
import { ErrorBox } from "./ErrorBox";
import { LessonPlayer } from "./LessonPlayer";
import { ReviewPanel } from "./ReviewPanel";
import { WorkshopPanel } from "./WorkshopPanel";
import { LessonReading } from "./LessonReading";
import { SourcesList } from "./SourcesList";
import { StopButton, StoppedNote } from "./StopGeneration";
import { SuggestPanel } from "./SuggestPanel";

const NOUNS = {
  lesson: "ta leçon",
  test: "ton test",
  exam: "ton examen",
  recap: "ton résumé express",
} as const;

export function LessonView() {
  const { id } = useParams<{ id: string }>();
  const [attempt, setAttempt] = useState(0);
  const [actionError, setActionError] = useState<string | null>(null);
  // Bilan d'un arrêt demandé ici.
  const [stopped, setStopped] = useState<string | null>(null);

  // Charge la leçon et, si elle n'a pas encore de contenu, lance son écriture par l'IA (en
  // arrière-plan : la page suit l'avancement). Pas de relance automatique après une erreur.
  const fetcher = useCallback(async () => {
    const lesson = await api.getLesson(Number(id));
    // Seuls les auteurs font écrire les leçons.
    // Un cours confié à l'app Claude attend que l'élève le lui demande.
    const waiting = lesson.locked || lesson.generating || lesson.generation_error || lesson.claude_app;
    if (!canWrite(lesson.role) || lesson.blocks !== null || waiting) return lesson;
    return api.generateLesson(lesson.id);
  }, [id]);
  const { data: lesson, error: loadError, reload, setData } = useResource(fetcher);
  usePolling(
    Boolean(lesson?.generating || lesson?.reviewing || lesson?.adaptation?.status === "running"),
    reload,
  );
  // Un résumé express affiché avec son contenu compte comme vu : il ouvre l'examen du niveau.
  // Appel explicite (le GET ne marque rien : un préchargement n'ouvre pas l'examen).
  const recapShown = lesson?.kind === "recap" && lesson.blocks !== null && !lesson.locked;
  const recapId = recapShown ? lesson.id : null;
  useEffect(() => {
    if (recapId === null) return;
    api.markSeen(recapId).catch(() => {
      // Sans gravité : le résumé sera marqué à la prochaine ouverture.
    });
  }, [recapId]);
  // Version affichée quand une adaptation est prête : la sienne (par défaut) ou l'originale.
  const [showAdapted, setShowAdapted] = useState(true);
  // Emplacement, dans la barre flottante du haut, de l'avancement dans la leçon (UI-19).
  const [progressSlot, setProgressSlot] = useState<HTMLDivElement | null>(null);
  // Mise à jour d'après une suggestion : le SuggestPanel la suit et prévient ici.
  const [applied, setApplied] = useState<Suggestion | null>(null);
  const onApply = useCallback(
    (s: Suggestion) => {
      setApplied(s.apply_status === "running" ? null : s);
      reload();
    },
    [reload],
  );
  const error = loadError ?? actionError;

  const start = async (force: boolean) => {
    if (!lesson) return;
    if (force && !window.confirm("Régénérer avec l'IA ? Le contenu actuel sera remplacé.")) return;
    setActionError(null);
    setStopped(null);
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
    return (
      <LessonFrame>
        {error ? <ErrorBox message={error} onRetry={reload} /> : <p className="text-zinc-500">Chargement…</p>}
      </LessonFrame>
    );

  const kindLabel = KIND_LABELS[lesson.kind];
  const noun = NOUNS[lesson.kind];
  const levelHref = `/courses/${lesson.course_id}/niveaux/${lesson.level_id}`;
  const next = nextStepLabel(lesson);

  return (
    <LessonFrame
      bar={
        <>
          <Link
            href={levelHref}
            aria-label="Quitter la leçon"
            title="Retour au niveau"
            className="text-2xl leading-none text-zinc-500"
          >
            ×
          </Link>
          <nav
            aria-label="Fil d'Ariane"
            className="min-w-0 flex-1 truncate text-sm font-bold text-indigo-600"
          >
            <Link href={`/courses/${lesson.course_id}`}>{lesson.course_title}</Link>
            <span aria-hidden className="text-zinc-400">
              {" · "}
            </span>
            <Link href={levelHref}>{lesson.level_title}</Link>
          </nav>
          <ModuleSteps lesson={lesson} />
        </>
      }
      progress={
        <>
          <div ref={setProgressSlot} />
          <UpdateNotice
            running={lesson.updating}
            done={applied?.lesson_id === lesson.id ? applied : null}
            onClose={() => setApplied(null)}
          />
        </>
      }
    >
      <header className="grid gap-1">
        <p className="eyebrow">{kindLabel ?? lesson.module_title}</p>
        <h1 className="text-4xl leading-tight font-bold">
          {lesson.title}{" "}
          {lesson.completed && (
            <span className="stamp ml-2 align-middle text-sm" title="Déjà terminé">
              Fait
            </span>
          )}
        </h1>
        {lesson.completed && lesson.updated && (
          <p className="rounded-xl border-[1.5px] border-teal-200 bg-teal-100 p-3 text-sm dark:border-teal-700 dark:bg-teal-700/20">
            🆕 Cette leçon a été bien modifiée depuis ton passage. Ton score est gardé ; refais-la pour voir
            la nouvelle version.
          </p>
        )}
        {(lesson.kind === "test" || lesson.kind === "exam") && lesson.completed && (
          <p className="text-sm">
            Meilleur score : {lesson.score_correct}/{lesson.score_total} ·{" "}
            {lesson.passed
              ? lesson.kind === "exam"
                ? "réussi ✅ · niveau validé"
                : "réussi ✅"
              : "à retenter (70 % requis)"}
          </p>
        )}
      </header>

      {lesson.locked && (
        <div className="rounded-xl border border-zinc-200 p-6 text-center dark:border-zinc-800">
          <p className="text-lg">🔒 {lesson.lock_reason ?? "Cette étape n'est pas encore ouverte."}</p>
          <p className="mt-1 text-sm text-zinc-500">
            {lesson.kind === "exam"
              ? "Le résumé express reprend tout le niveau en accéléré ; une fois lu, il ouvre l'examen."
              : "On avance dans l'ordre. Le test d'une section, réussi (70 %), la valide sans faire ses leçons."}
          </p>
          <Link href={levelHref} className={`${buttonClass} mt-3 inline-block`}>
            Voir ce qu&apos;il reste
          </Link>
        </div>
      )}

      {lesson.role === "owner" && lesson.claude_app && !lesson.blocks && !lesson.locked && (
        <ClaudePanel
          course={{ id: lesson.course_id, title: lesson.course_title, topic: "", status: "ready" }}
          onChange={reload}
          onProgress={reload}
          ask={`écris l'étape « ${lesson.title} » (lecon_id ${lesson.id}).`}
        />
      )}

      {lesson.generating && !(lesson.claude_app && !lesson.blocks) && (
        <div
          role="status"
          className="grid gap-2 rounded-xl border border-dashed border-indigo-300 p-6 text-center dark:border-indigo-800"
        >
          <p className="text-lg">✨ L&apos;IA écrit {noun}…</p>
          <p className="text-sm text-zinc-500">
            Ça peut prendre une à deux minutes. Tu peux quitter la page, ça continue sans toi.
          </p>
          {canWrite(lesson.role) && !lesson.claude_app && (
            <StopButton
              courseId={lesson.course_id}
              onStopped={(course) => {
                setStopped(course.stopped ?? null);
                reload();
              }}
              label="Arrêter l'écriture"
              hint="Arrête tout ce qui s'écrit dans ce cours ; ce qui est déjà écrit reste."
              className="justify-center"
            />
          )}
        </div>
      )}

      {!canWrite(lesson.role) && !lesson.blocks && !lesson.locked && (
        <p className="rounded-xl border border-zinc-200 p-6 text-center dark:border-zinc-800">
          L&apos;auteur du cours n&apos;a pas encore fait écrire cette étape.
        </p>
      )}

      {canWrite(lesson.role) && !lesson.generating && lesson.generation_error && (
        <div className="grid gap-3">
          {lesson.stopped ? (
            <StoppedNote
              title="Écriture arrêtée."
              text="Rien n'est gardé de cette étape : elle sera écrite depuis le début."
            />
          ) : (
            <ErrorBox message={`L'écriture a échoué : ${lesson.generation_error}`} />
          )}
          {!lesson.claude_app && (
            <button
              type="button"
              className={`${buttonClass} w-fit`}
              onClick={() => start(lesson.blocks !== null)}
            >
              {lesson.stopped ? "Écrire cette étape" : "Réessayer"}
            </button>
          )}
        </div>
      )}

      {/* Réécriture arrêtée : la version d'avant est de nouveau affichée. */}
      {stopped && lesson.blocks && !lesson.generating && (
        <StoppedNote title="Écriture arrêtée." text={stopped} />
      )}

      {error && <ErrorBox message={error} />}

      {lesson.blocks && !lesson.generating && canWrite(lesson.role) && (
        <WorkshopPanel lessonId={lesson.id} onUpdated={reload} />
      )}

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
            adapted={showAdapted && lesson.adaptation?.status === "ready"}
            onCompleted={setData}
            progressSlot={progressSlot}
          />
          <footer className="flex flex-wrap items-center gap-4 border-t border-zinc-200 pt-6 text-sm dark:border-zinc-800">
            {lesson.previous_lesson_id && (
              <Link
                href={`/lessons/${lesson.previous_lesson_id}`}
                className="text-indigo-600 hover:underline"
              >
                ← Précédent
              </Link>
            )}
            {lesson.role === "owner" && lesson.claude_app ? (
              <CopyButton
                text={rewriteMessage(lesson)}
                label="Copier une demande de réécriture pour Claude"
                className="ml-auto text-zinc-500 hover:underline"
              />
            ) : canWrite(lesson.role) ? (
              <button
                type="button"
                className="ml-auto text-zinc-500 hover:underline"
                onClick={() => start(true)}
              >
                {lesson.kind === "lesson"
                  ? "Régénérer la leçon"
                  : lesson.kind === "recap"
                    ? "Régénérer le résumé express"
                    : "Nouvelles questions"}
              </button>
            ) : (
              <span className="ml-auto" />
            )}
            {/* Lien vers la suite seulement pour une étape déjà faite : avant, on le confondait avec
                « Continuer » de la leçon (UI-20) ; l'étape suivante s'ouvre alors après validation. */}
            {lesson.completed && next && (
              <Link href={`/lessons/${lesson.next_lesson_id}`} className="btn btn-ghost">
                {next} →
              </Link>
            )}
          </footer>
          <section
            aria-label="Autour de cette leçon"
            className="grid gap-6 rounded-[18px] bg-zinc-100/60 p-6 dark:bg-zinc-900/40"
          >
            <h2 className="font-sans text-sm font-bold tracking-wide text-zinc-500 uppercase">
              Autour de cette leçon
            </h2>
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
            {lesson.written_by ? (
              <p className="text-xs text-zinc-500">
                ✍️ Écrit par l&apos;IA de {lesson.written_by}
                {lesson.generated_by && ` (${lesson.generated_by})`}
              </p>
            ) : (
              lesson.generated_by && <p className="text-xs text-zinc-500">Écrit par {lesson.generated_by}</p>
            )}
            {lesson.kind === "lesson" && <LessonReading lesson={lesson} onChange={setData} />}
            {canWrite(lesson.role) && <ReviewPanel lesson={lesson} onChange={afterReviewAction} />}
            <SuggestPanel
              key={lesson.id}
              lessonId={lesson.id}
              compact
              editable={canWrite(lesson.role)}
              onApply={onApply}
            />
          </section>
          <AssistantDock courseId={lesson.course_id} lessonId={lesson.id} />
        </>
      )}
    </LessonFrame>
  );
}

/**
 * Mise en page d'une leçon (M07) : barre de leçon flottante en haut (fil d'Ariane, avancement
 * du module, puis avancement dans la leçon), colonne de lecture centrée.
 */
function LessonFrame({
  bar,
  progress,
  children,
}: {
  bar?: ReactNode;
  progress?: ReactNode;
  children: ReactNode;
}) {
  return (
    <>
      <header className="topbar sticky top-0 z-10 flex-col items-stretch gap-2">
        <div className="flex items-center gap-4">{bar}</div>
        {progress}
      </header>
      <div className="mx-auto grid w-full max-w-3xl grid-cols-1 gap-8 px-6 py-8">{children}</div>
    </>
  );
}

/**
 * Mise à jour de la leçon d'après une suggestion, dans la barre du haut : visible où qu'on en
 * soit dans la page. La leçon reste lisible pendant ce temps.
 */
function UpdateNotice({
  running,
  done,
  onClose,
}: {
  running: boolean;
  done: Suggestion | null;
  onClose: () => void;
}) {
  if (running)
    return (
      <p role="status" className="flex items-center gap-2 text-sm">
        <span
          aria-hidden
          className="size-3.5 shrink-0 animate-spin rounded-full border-2 border-indigo-600 border-t-transparent"
        />
        <span>
          L&apos;IA met à jour la leçon d&apos;après ta suggestion…{" "}
          <span className="text-zinc-500">Tu peux continuer à lire.</span>
        </span>
      </p>
    );
  if (!done?.apply_status) return null;
  const see = () =>
    document.querySelector("[data-fresh]")?.scrollIntoView({ behavior: "smooth", block: "center" });
  return (
    <p role="status" className="flex items-start gap-3 text-sm">
      <span className="min-w-0 flex-1">
        <strong>{APPLY_LABELS[done.apply_status]}</strong>
        {done.apply_note && ` : ${done.apply_note}`}
      </span>
      {done.apply_status === "applied" && (
        <button type="button" className="font-semibold text-indigo-600 hover:underline" onClick={see}>
          Voir
        </button>
      )}
      <button type="button" aria-label="Fermer" className="text-zinc-500" onClick={onClose}>
        ×
      </button>
    </p>
  );
}

const STEP_STATE_LABELS = { done: "faite", current: "en cours", todo: "à faire" } as const;

/**
 * Avancement du module en haut de la leçon (UI-19) : une pastille par étape (carré pour un
 * test ou un examen), la leçon ouverte en allongé ; chaque pastille mène à son étape.
 */
function ModuleSteps({ lesson }: { lesson: Lesson }) {
  const steps = lesson.module_steps;
  if (steps.length < 2) return null;
  const { states, position, done } = moduleProgress(steps, lesson.id);
  return (
    <nav
      aria-label={`Module « ${lesson.module_title} » : étape ${position} sur ${steps.length}, ${done} faite${done > 1 ? "s" : ""}`}
      className="flex shrink-0 items-center gap-2"
    >
      <span aria-hidden className="hidden max-w-56 truncate text-sm text-zinc-500 md:inline">
        {lesson.module_title}
      </span>
      <ol className="flex items-center gap-1">
        {steps.map((step, i) => {
          const state = states[i];
          return (
            <li key={step.id} className="flex">
              <Link
                href={`/lessons/${step.id}`}
                title={`${i + 1}. ${step.title} (${STEP_STATE_LABELS[state]})`}
                aria-current={state === "current" ? "step" : undefined}
                className={`block h-2.5 transition-all ${state === "current" ? "w-5" : "w-2.5"} ${
                  step.kind === "lesson" ? "rounded-full" : "rounded-[3px]"
                } ${
                  state === "done"
                    ? "bg-emerald-600"
                    : state === "current"
                      ? "bg-red-600"
                      : "bg-zinc-200 hover:bg-zinc-300 dark:bg-zinc-700 dark:hover:bg-zinc-600"
                }`}
              >
                <span className="sr-only">{step.title}</span>
              </Link>
            </li>
          );
        })}
      </ol>
      <span className="text-sm font-bold whitespace-nowrap text-zinc-500 tabular-nums">
        {position}/{steps.length}
      </span>
      {position === steps.length && nextStepLabel(lesson) === "Module suivant" && (
        <Link
          href={`/lessons/${lesson.next_lesson_id}`}
          title="Module suivant"
          className="text-sm font-bold whitespace-nowrap text-indigo-600 hover:underline dark:text-indigo-300"
        >
          <span className="hidden md:inline">Module suivant </span>→
        </Link>
      )}
    </nav>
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

  // Rien d'adapté : une simple ligne discrète, pour ne pas charger le haut de la leçon.
  if (!adaptation && !open && !error) {
    return (
      <p className="-mt-2 flex flex-wrap items-center gap-x-2 text-sm text-zinc-500">
        🎯 Cette leçon ne te convient pas tout à fait ?
        <button
          type="button"
          className="font-semibold text-indigo-600 hover:underline dark:text-indigo-300"
          onClick={() => setOpen(true)}
        >
          Adapter pour moi
        </button>
      </p>
    );
  }

  return (
    <div className="card grid gap-3 text-sm">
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
              className="input"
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
