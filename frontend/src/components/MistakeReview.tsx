"use client";

import Link from "next/link";
import { useState } from "react";
import { api, type Mistake, type Reward } from "@/lib/api";
import { dueLabel, expectedAnswer, exercisePrompt, notifyLearning } from "@/lib/learning";
import { BlockView } from "./blocks/BlockView";
import { LessonIdProvider } from "./blocks/LessonContext";
import { Markdown } from "./blocks/Markdown";
import { ErrorBox } from "./ErrorBox";

/**
 * Une erreur du carnet : l'exercice raté, la réponse donnée, quand elle revient.
 * `inCourse` : sur la page du cours, le titre du cours n'est pas répété.
 */
export function MistakeCard({
  mistake: m,
  today,
  inCourse = false,
}: {
  mistake: Mistake;
  today: string;
  inCourse?: boolean;
}) {
  const expected = expectedAnswer(m.block);
  return (
    <article className="card grid gap-2">
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <Link href={`/lessons/${m.lesson_id}`} className="font-semibold text-indigo-600 dark:text-indigo-300">
          {inCourse ? m.lesson_title : `${m.course_title} · ${m.lesson_title}`}
        </Link>
        {m.notions.map((n) => (
          <span key={n} className="tag">
            {n}
          </span>
        ))}
        <span className="ml-auto text-zinc-500">
          {m.status === "fixed" ? "corrigée ✓" : dueLabel(m.due, today)}
        </span>
      </div>
      <div className="reading">
        <Markdown>{exercisePrompt(m.block)}</Markdown>
      </div>
      {m.given && (
        <p className="text-sm">
          Ta réponse : <span className="text-red-600">{m.given}</span>
          {m.times_wrong > 1 && <span className="text-zinc-500"> · ratée {m.times_wrong} fois</span>}
        </p>
      )}
      {expected && (
        <details className="text-sm">
          <summary className="cursor-pointer text-zinc-500">Voir la bonne réponse</summary>
          <p className="text-emerald-700 dark:text-emerald-400">Juste : {expected}</p>
        </details>
      )}
    </article>
  );
}

/** Révision des erreurs du jour, une par une : on refait l'exercice. */
export function ReviewSession({ mistakes, onDone }: { mistakes: Mistake[]; onDone: () => void }) {
  const [index, setIndex] = useState(0);
  const [result, setResult] = useState<{ correct: boolean; reward: Reward | null } | null>(null);
  const [xp, setXp] = useState(0);
  const [fixed, setFixed] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const current = mistakes[index];

  if (!current)
    return (
      <section className="card pop grid justify-items-start gap-3">
        <p className="flex items-center gap-3 font-display text-2xl font-bold">
          <span className="stamp stamp-in text-sm">Revu</span> Révision terminée
        </p>
        <p>
          +{xp} XP · {fixed} erreur{fixed > 1 ? "s" : ""} corrigée{fixed > 1 ? "s" : ""}
        </p>
        <button type="button" className="btn" onClick={onDone}>
          Terminer
        </button>
      </section>
    );

  const answer = (correct: boolean, given = "") => {
    setError(null);
    api.reviewMistake(current.id, correct, given).then(
      (out) => {
        setResult({ correct, reward: out.reward });
        setXp((x) => x + (out.reward?.xp ?? 0));
        setFixed((f) => f + (out.reward?.mistakes_fixed ?? 0));
        notifyLearning();
      },
      (e: unknown) => setError(e instanceof Error ? e.message : String(e)),
    );
  };

  return (
    <section className="grid gap-4">
      <header className="flex items-center justify-between gap-3">
        <button type="button" className="btn btn-ghost btn-sm" onClick={onDone}>
          ✕ Quitter
        </button>
        <span className="text-sm text-zinc-500">
          Erreur {index + 1} sur {mistakes.length} · {current.course_title} · {current.lesson_title}
        </span>
      </header>
      <div className="card" key={current.id}>
        <LessonIdProvider value={current.lesson_id}>
          <BlockView block={current.block} onAnswered={answer} />
        </LessonIdProvider>
      </div>
      {error && <ErrorBox message={error} />}
      {result && (
        <div className={result.correct ? "panel-ok" : "panel-ko"}>
          {result.correct
            ? result.reward?.mistakes_fixed
              ? "Corrigée ! Elle quitte ton carnet."
              : "Juste ! Elle reviendra dans 3 jours pour vérifier."
            : "Pas encore : elle revient demain. Relis l'explication ci-dessus."}
          {result.reward && result.reward.xp > 0 && <b> +{result.reward.xp} XP</b>}
          <div className="mt-3">
            <button
              type="button"
              className="btn"
              onClick={() => {
                setResult(null);
                setIndex((i) => i + 1);
              }}
            >
              {index + 1 < mistakes.length ? "Suivante →" : "Terminer"}
            </button>
          </div>
        </div>
      )}
    </section>
  );
}
