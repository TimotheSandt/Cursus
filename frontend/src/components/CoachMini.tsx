"use client";

import { useState } from "react";
import { api, type CoachSession } from "@/lib/api";
import { BlockView } from "./blocks/BlockView";
import { ErrorBox } from "./ErrorBox";

type Score = { correct: number; total: number; record: boolean };

/**
 * Mini cours de révision (ASR-12) : tout le périmètre en très condensé, puis un test qui
 * résume tout. À relire quand on a déjà tout révisé et qu'on veut tout revoir vite.
 */
export function CoachMini({
  session,
  onChange,
}: {
  session: CoachSession;
  onChange: (s: CoachSession) => void;
}) {
  const mini = session.mini;
  const [busy, setBusy] = useState(false);
  // Score en cours d'envoi : pas de réécriture du mini cours pendant ce temps.
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // Réponses du test en cours (index → réponse donnée) ; `round` remet le test à zéro. Le score
  // est calculé par le serveur à partir de ces réponses.
  const [answers, setAnswers] = useState<Record<number, string>>({});
  const [round, setRound] = useState(0);
  const [score, setScore] = useState<Score | null>(null);

  const prepare = async () => {
    setBusy(true);
    setError(null);
    try {
      onChange(await api.newMini(session.id));
      setAnswers({});
      setScore(null);
      setRound((r) => r + 1);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  const answered = async (index: number, given: string) => {
    if (!mini || index in answers) return;
    const next = { ...answers, [index]: given };
    setAnswers(next);
    if (Object.keys(next).length < mini.test.length) return;
    setSaving(true);
    try {
      const out = await api.miniResult(
        session.id,
        mini.test.map((_, i) => next[i] ?? ""),
      );
      setScore({ correct: out.correct, total: out.total, record: out.best });
      onChange(out.session);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setSaving(false);
    }
  };

  const retry = () => {
    setError(null);
    setAnswers({});
    setScore(null);
    setRound((r) => r + 1);
  };

  if (!mini)
    return (
      <div className="card grid gap-3">
        <h2 className="text-xl font-bold">📘 Mini cours de révision</h2>
        <p className="text-sm text-zinc-600 dark:text-zinc-400">
          Tout ce que tu révises en quelques minutes : l&apos;essentiel, les méthodes et tes pièges, puis un
          test qui résume tout. Idéal quand tu as déjà tout révisé et que tu veux tout revoir vite, la veille
          de l&apos;examen par exemple.
        </p>
        <button type="button" className="btn btn-rust w-fit" disabled={busy} onClick={() => void prepare()}>
          {busy ? "L'assistant écrit le mini cours…" : "Écrire mon mini cours"}
        </button>
        {error && <ErrorBox message={error} />}
      </div>
    );

  const done = Object.keys(answers).length;
  return (
    <div className="grid gap-5">
      <article className="card grid gap-4" aria-label="Mini cours">
        <p className="eyebrow">📘 Mini cours de révision</p>
        <h2 className="font-display text-2xl font-bold text-[var(--heading)]">{mini.title}</h2>
        {mini.blocks.map((block, i) => (
          <BlockView key={`${round}-b${i}`} block={block} onAnswered={() => undefined} />
        ))}
      </article>

      <section className="card grid gap-4" aria-label="Test récapitulatif">
        <div className="flex flex-wrap items-baseline gap-3">
          <h2 className="text-xl font-bold">🧩 Test récapitulatif</h2>
          <span className="text-sm text-zinc-500">
            {done}/{mini.test.length} réponses
            {mini.best && ` · meilleur score : ${mini.best.correct}/${mini.best.total}`}
          </span>
        </div>
        {mini.test.map((question, i) => (
          <div
            key={`${round}-q${i}`}
            className="grid gap-2 border-t border-[var(--line)] pt-4 first:border-0 first:pt-0"
          >
            <span className="text-xs font-semibold text-zinc-500">Question {i + 1}</span>
            <BlockView block={question} onAnswered={(_, given) => void answered(i, given ?? "")} />
          </div>
        ))}
        {score && (
          <div
            className={`pop grid gap-1 ${score.correct * 2 >= score.total ? "panel-ok" : "panel-ko"}`}
            role="status"
          >
            {score.record && <span className="stamp stamp-in w-fit">Meilleur score</span>}
            <p className="font-display text-2xl font-bold">
              {score.correct}/{score.total}
            </p>
            <p className="text-sm">
              {score.correct === score.total
                ? "Tout est en place : tu es prêt."
                : "Relis les explications des questions ratées, puis retente le test."}
            </p>
          </div>
        )}
        <div className="flex flex-wrap gap-2">
          {done === mini.test.length && !saving && (
            <button type="button" className="btn btn-sm" onClick={retry}>
              Refaire le test
            </button>
          )}
          <button
            type="button"
            className="btn btn-ghost btn-sm"
            disabled={busy || saving}
            onClick={() => void prepare()}
          >
            {busy ? "Réécriture…" : "Réécrire avec toute la séance"}
          </button>
        </div>
        {error && <ErrorBox message={error} />}
      </section>
    </div>
  );
}
