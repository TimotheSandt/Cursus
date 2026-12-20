"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { api, type Lesson } from "@/lib/api";
import { isExercise } from "@/lib/blocks";
import { answerResults, notifyLearning } from "@/lib/learning";
import { comboOf } from "@/lib/motivation";
import { playCorrect } from "@/lib/sounds";
import { BlockView } from "./blocks/BlockView";
import { buttonClass } from "./blocks/Feedback";
import { ComboToast } from "./ComboToast";
import { RewardPanel } from "./RewardPanel";

/** Part de bonnes réponses pour réussir un test, un résumé express ou un examen (comme l'API). */
const PASS_RATIO = 0.7;

const FINISHED_LABELS: Record<Exclude<Lesson["kind"], "lesson">, string> = {
  test: "Test terminé",
  exam: "Examen du niveau terminé",
  recap: "Résumé express terminé",
};

/** Message après un test noté, selon son type et sa réussite. */
function resultMessage(kind: Exclude<Lesson["kind"], "lesson">, passed: boolean): string {
  if (kind === "recap")
    return passed
      ? "Niveau validé ! ✅ Tu peux passer au niveau suivant."
      : "Pas encore : 70 % de bonnes réponses sont demandés. Suis les leçons du niveau, ou retente le résumé.";
  if (kind === "exam")
    return passed
      ? "Réussi ✅ Niveau validé !"
      : "Pas encore : 70 % de bonnes réponses sont demandés. Revois les leçons du niveau, puis retente.";
  return passed
    ? "Réussi ✅"
    : "Pas encore : 70 % de bonnes réponses sont demandés. Revois les leçons du module, puis retente.";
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
  const blocks = lesson.blocks ?? [];
  const [revealed, setRevealed] = useState(1);
  const [answers, setAnswers] = useState<Record<number, { correct: boolean; given: string }>>({});
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState<Lesson | null>(null);
  const [error, setError] = useState<string | null>(null);
  const endRef = useRef<HTMLDivElement>(null);

  const current = revealed - 1;
  const waitingForAnswer = isExercise(blocks[current]) && !(current in answers);
  const finished = revealed >= blocks.length && !waitingForAnswer;
  const total = blocks.filter(isExercise).length;
  const correct = Object.values(answers).filter((a) => a.correct).length;
  // Bonnes réponses d'affilée : une bulle qui monte et un son un peu plus aigu à chaque fois.
  const combo = comboOf(answers);
  const answered = Object.keys(answers).length;

  const onAnswered = (i: number, ok: boolean, given: string) => {
    if (i in answers) return;
    const next = { ...answers, [i]: { correct: ok, given } };
    setAnswers(next);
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
    <div className="grid gap-6">
      {progressSlot ? createPortal(progressBar, progressSlot) : progressBar}

      {blocks.slice(0, revealed).map((block, i) => (
        <section key={i} className="animate-[fadein_.3s_ease-out]" data-block-type={block.type}>
          <BlockView block={block} onAnswered={(ok, given = "") => onAnswered(i, ok, given)} />
        </section>
      ))}

      {!saved && combo >= 2 && <ComboToast key={answered} combo={combo} />}

      <div ref={endRef}>
        {!finished && !waitingForAnswer && (
          <button type="button" className={buttonClass} onClick={() => setRevealed((r) => r + 1)}>
            Continuer
          </button>
        )}
        {finished && !saved && (
          <div className="panel-ok pop">
            {lesson.kind === "lesson" ? (
              <>
                <p className="flex items-center gap-3 font-display text-2xl font-bold">
                  <span className="stamp stamp-in text-sm">Terminé</span> Leçon terminée
                </p>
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
                  {FINISHED_LABELS[lesson.kind]} : {correct} / {total} (
                  {total ? Math.round((correct / total) * 100) : 0} %)
                </p>
                <p className="text-sm">
                  {resultMessage(lesson.kind, total > 0 && correct / total >= PASS_RATIO)}
                </p>
              </>
            )}
            <button type="button" className={`${buttonClass} mt-3`} disabled={saving} onClick={finish}>
              {saving
                ? "Enregistrement…"
                : lesson.kind === "lesson"
                  ? "Valider la leçon"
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
            {saved.passed && (saved.kind === "recap" || saved.kind === "exam") && (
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
            {saved.next_lesson_id ? (
              <Link href={`/lessons/${saved.next_lesson_id}`} className={buttonClass}>
                Suivant →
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
  );
}
