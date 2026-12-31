"use client";

import Link from "next/link";
import { useEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { api, type Lesson } from "@/lib/api";
import { quizOrders } from "@/lib/answers";
import { isExercise } from "@/lib/blocks";
import { answerResults, notifyLearning } from "@/lib/learning";
import { followUpdate, sameBlocks, startReading } from "@/lib/liveLesson";
import { comboOf } from "@/lib/motivation";
import { playCorrect } from "@/lib/sounds";
import { BlockView } from "./blocks/BlockView";
import { buttonClass } from "./blocks/Feedback";
import { LessonIdProvider } from "./blocks/LessonContext";
import { ComboToast } from "./ComboToast";
import { RewardPanel } from "./RewardPanel";

/** Part de bonnes réponses pour réussir un test ou un examen (comme l'API). */
const PASS_RATIO = 0.7;

/** Étapes notées : un test de section ou l'examen du niveau (pas les leçons ni le résumé express). */
type Graded = "test" | "exam";

const FINISHED_LABELS: Record<Graded, string> = {
  test: "Test terminé",
  exam: "Examen du niveau terminé",
};

/** Message après un test noté, selon son type et sa réussite. */
function resultMessage(kind: Graded, passed: boolean): string {
  if (kind === "exam")
    return passed
      ? "Réussi ✅ Niveau validé !"
      : "Pas encore : 70 % de bonnes réponses sont demandés. Revois les leçons du niveau, puis retente.";
  return passed
    ? "Réussi ✅"
    : "Pas encore : 70 % de bonnes réponses sont demandés. Refais la section, ou retente le test tout de suite.";
}

/**
 * Lecteur de leçon : les blocs apparaissent un par un. Un exercice doit être vérifié
 * avant de continuer, comme sur Brilliant.
 */
export function LessonPlayer({
  lesson,
  onCompleted,
  adapted = false,
  progressSlot = null,
}: {
  lesson: Lesson;
  onCompleted: (l: Lesson) => void;
  /** Les blocs affichés sont ceux de la version adaptée au compte. */
  adapted?: boolean;
  /** Emplacement de la barre d'avancement (haut de page flottant) ; sinon, au-dessus des blocs. */
  progressSlot?: HTMLElement | null;
}) {
  const [reading, setReading] = useState(() => startReading(lesson.blocks ?? []));
  // Leçon modifiée pendant la lecture (suggestion appliquée) : on garde sa place et ses réponses.
  if (lesson.blocks && lesson.blocks !== reading.blocks) {
    setReading(
      sameBlocks(reading.blocks, lesson.blocks)
        ? { ...reading, blocks: lesson.blocks }
        : followUpdate(reading, lesson.blocks),
    );
  }
  const { blocks, ids, fresh, revealed, answers } = reading;
  // Bonnes réponses réparties entre les places sur toute la leçon.
  const orders = useMemo(() => {
    const quizzes = blocks.filter((b) => b.type === "quiz");
    const found = quizOrders(quizzes);
    return new Map(quizzes.map((b, i) => [b, found[i]]));
  }, [blocks]);
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState<Lesson | null>(null);
  const [error, setError] = useState<string | null>(null);
  const endRef = useRef<HTMLDivElement>(null);

  const current = revealed - 1;
  // Le bloc en cours, ou un exercice déjà passé qui vient d'être changé.
  const waitingForAnswer = blocks.slice(0, revealed).some((b, i) => isExercise(b) && !(i in answers));
  const finished = revealed >= blocks.length && !waitingForAnswer;
  const total = blocks.filter(isExercise).length;
  const graded = lesson.kind === "test" || lesson.kind === "exam";

  // Retenter tout de suite (test raté) : on repart du premier bloc.
  const retry = () => {
    setReading(startReading(blocks));
    setSaved(null);
    setError(null);
  };
  const correct = Object.values(answers).filter((a) => a.correct).length;
  const attemptPassed = total > 0 && correct / total >= PASS_RATIO;
  // Test déjà réussi, raté en le rejouant : le meilleur score est gardé (comme l'API).
  const best = saved ?? lesson;
  const keptBest = graded && finished && !attemptPassed && best.passed === true;
  const keptBestNote = keptBest ? (
    <p className="text-sm font-semibold">
      Ton meilleur score ({best.score_correct}/{best.score_total}) est conservé :{" "}
      {lesson.kind === "exam" ? "l'examen reste réussi" : "le test reste réussi"}.
    </p>
  ) : null;
  // Bonnes réponses d'affilée : une bulle qui monte et un son un peu plus aigu à chaque fois.
  const combo = comboOf(answers);
  const answered = Object.keys(answers).length;

  const onAnswered = (i: number, ok: boolean, given: string) => {
    if (i in answers) return;
    const next = { ...answers, [i]: { correct: ok, given } };
    setReading((r) => ({ ...r, answers: next }));
    if (ok) playCorrect(comboOf(next));
  };

  useEffect(() => {
    if (revealed > 1) endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [revealed, finished]);

  const finish = async () => {
    setSaving(true);
    setError(null);
    try {
      const updated = await api.recordProgress(lesson.id, correct, total, answerResults(answers), adapted);
      notifyLearning();
      setSaved(updated);
      onCompleted(updated);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setSaving(false);
    }
  };

  const progressBar = (
    <div
      className="flex gap-1"
      role="progressbar"
      aria-label="Avancement dans la leçon"
      aria-valuemin={0}
      aria-valuemax={blocks.length}
      aria-valuenow={revealed}
    >
      {blocks.map((_, i) => (
        <span
          key={i}
          className={`h-1.5 flex-1 rounded-full transition-colors ${
            i < current || (i === current && finished)
              ? "bg-emerald-600"
              : i === current
                ? "bg-red-600"
                : "bg-zinc-200 dark:bg-zinc-700"
          }`}
        />
      ))}
    </div>
  );

  return (
    <LessonIdProvider value={lesson.id}>
      <div className="grid grid-cols-1 gap-6">
        {progressSlot ? createPortal(progressBar, progressSlot) : progressBar}

        {blocks.slice(0, revealed).map((block, i) => (
          <section
            key={ids[i]}
            className="animate-[fadein_.3s_ease-out]"
            data-block-type={block.type}
            data-fresh={fresh.includes(ids[i]) || undefined}
          >
            {fresh.includes(ids[i]) && (
              <p className="mb-2 w-fit rounded-full bg-teal-100 px-3 py-0.5 text-xs font-bold text-teal-700 dark:bg-teal-700/20 dark:text-teal-200">
                ✏️ Mis à jour
              </p>
            )}
            <BlockView
              block={block}
              onAnswered={(ok, given = "") => onAnswered(i, ok, given)}
              choiceOrder={block.type === "quiz" ? orders.get(block) : undefined}
            />
          </section>
        ))}

        {!saved && combo >= 2 && <ComboToast key={answered} combo={combo} />}

        <div ref={endRef}>
          {!finished && !waitingForAnswer && (
            <button
              type="button"
              className={buttonClass}
              onClick={() => setReading((r) => ({ ...r, revealed: r.revealed + 1 }))}
            >
              Continuer
            </button>
          )}
          {finished && !saved && (
            <div className="panel-ok pop">
              {!graded ? (
                <>
                  <p className="flex items-center gap-3 font-display text-2xl font-bold">
                    <span className="stamp stamp-in text-sm">Terminé</span>{" "}
                    {lesson.kind === "recap" ? "Résumé express terminé" : "Leçon terminée"}
                  </p>
                  {lesson.kind === "recap" && (
                    <p className="text-sm">Place à l&apos;examen du niveau : réussi (70 %), il le valide.</p>
                  )}
                  {total > 0 && (
                    <p className="text-sm">
                      {correct} / {total} exercice{total > 1 ? "s" : ""} réussi{correct > 1 ? "s" : ""} du
                      premier coup.
                    </p>
                  )}
                </>
              ) : (
                <>
                  <p className="font-semibold">
                    {FINISHED_LABELS[lesson.kind as Graded]} : {correct} / {total} (
                    {total ? Math.round((correct / total) * 100) : 0} %)
                  </p>
                  <p className="text-sm">{resultMessage(lesson.kind as Graded, attemptPassed)}</p>
                  {keptBestNote}
                </>
              )}
              <button type="button" className={`${buttonClass} mt-3`} disabled={saving} onClick={finish}>
                {saving
                  ? "Enregistrement…"
                  : lesson.kind === "lesson"
                    ? "Valider la leçon"
                    : lesson.kind === "recap"
                      ? "Terminer le résumé"
                      : "Enregistrer mon score"}
              </button>
              {error && <p className="mt-2 text-sm text-red-600">{error}</p>}
            </div>
          )}
          {saved?.reward && (
            <RewardPanel reward={saved.reward} lessonTitle={saved.title} score={{ correct, total }} />
          )}
          {saved && (
            <div className="mt-4 flex flex-wrap items-center gap-3">
              {keptBestNote}
              {saved.passed && saved.kind === "exam" && (
                <p className="flex w-full items-center gap-3 font-semibold text-emerald-700 dark:text-emerald-400">
                  <span className="stamp stamp-in">Niveau validé</span>« {saved.level_title} » est acquis.
                </p>
              )}
              {saved.reward && saved.reward.new_mistakes > 0 && (
                <Link href="/erreurs" className="btn btn-ghost">
                  {saved.reward.new_mistakes > 1
                    ? `Revoir mes ${saved.reward.new_mistakes} erreurs`
                    : "Revoir mon erreur"}
                </Link>
              )}
              {saved.passed === false && (
                <>
                  <button type="button" className={buttonClass} onClick={retry}>
                    Retenter {saved.kind === "exam" ? "l'examen" : "le test"}
                  </button>
                  {saved.section_first_lesson_id && (
                    <Link href={`/lessons/${saved.section_first_lesson_id}`} className="btn btn-ghost">
                      Refaire la section
                    </Link>
                  )}
                </>
              )}
              {saved.passed === false ? null : saved.next_lesson_id ? (
                <Link href={`/lessons/${saved.next_lesson_id}`} className={buttonClass}>
                  {saved.kind === "recap" ? "Passer l'examen →" : "Étape suivante →"}
                </Link>
              ) : saved.choose_path ? (
                <Link href={`/courses/${saved.course_id}#chemins`} className={buttonClass}>
                  Choisir mon chemin →
                </Link>
              ) : (
                <p className="font-semibold">Tu as fini le cours ! 🏆</p>
              )}
              <Link href={`/courses/${saved.course_id}/niveaux/${saved.level_id}`} className="btn btn-ghost">
                Retour au niveau
              </Link>
              <Link href={`/courses/${saved.course_id}`} className="btn btn-ghost">
                Chemin du cours
              </Link>
            </div>
          )}
        </div>
      </div>
    </LessonIdProvider>
  );
}
