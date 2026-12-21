"use client";

import { useEffect, useRef, useState } from "react";
import { api, type CoachSession } from "@/lib/api";
import { formatSeconds, RACE_PENALTY, raceTime } from "@/lib/coach";
import { BlockView } from "./blocks/BlockView";
import { ErrorBox } from "./ErrorBox";

type Run = { index: number; correct: number; wrong: number; answered: boolean };
type Finish = { correct: number; total: number; seconds: number; record: boolean };

/** Délai avant la question suivante, le temps de voir si c'était juste. */
const NEXT_DELAY = 900;

/**
 * Course contre la montre (ASR-08) : questions rapides sur la séance, chrono qui tourne,
 * pénalité par erreur ; le meilleur résultat est gardé.
 */
export function CoachRace({
  session,
  onChange,
}: {
  session: CoachSession;
  onChange: (s: CoachSession) => void;
}) {
  const race = session.race;
  const [run, setRun] = useState<Run | null>(null);
  const [elapsed, setElapsed] = useState(0);
  const [finish, setFinish] = useState<Finish | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const startedAt = useRef(0);
  const [round, setRound] = useState(0);

  useEffect(() => {
    if (!run) return;
    const timer = window.setInterval(() => setElapsed((Date.now() - startedAt.current) / 1000), 100);
    return () => window.clearInterval(timer);
  }, [run]);

  const prepare = async () => {
    setBusy(true);
    setError(null);
    setFinish(null);
    try {
      onChange(await api.newRace(session.id));
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  const start = () => {
    setRound((r) => r + 1);
    startedAt.current = Date.now();
    setElapsed(0);
    setFinish(null);
    setRun({ index: 0, correct: 0, wrong: 0, answered: false });
  };

  const end = async (done: Run) => {
    if (!race) return;
    const seconds = raceTime((Date.now() - startedAt.current) / 1000, done.wrong);
    setRun(null);
    try {
      const out = await api.raceResult(session.id, done.correct, seconds);
      setFinish({ correct: done.correct, total: race.questions.length, seconds, record: out.best });
      onChange(out.session);
    } catch (e) {
      setFinish({ correct: done.correct, total: race.questions.length, seconds, record: false });
      setError(e instanceof Error ? e.message : String(e));
    }
  };

  const answered = (correct: boolean) => {
    if (!run || run.answered || !race) return;
    const next = {
      ...run,
      answered: true,
      correct: run.correct + (correct ? 1 : 0),
      wrong: run.wrong + (correct ? 0 : 1),
    };
    setRun(next);
    window.setTimeout(() => {
      if (next.index + 1 >= race.questions.length) void end(next);
      else setRun({ ...next, index: next.index + 1, answered: false });
    }, NEXT_DELAY);
  };

  if (!race)
    return (
      <div className="card grid gap-3">
        <h2 className="text-xl font-bold">🏁 Course contre la montre</h2>
        <p className="text-sm text-zinc-600 dark:text-zinc-400">
          8 à 12 questions éclair sur ce que tu révises, surtout l&apos;essentiel et tes points faibles. Le
          chrono tourne, chaque erreur ajoute {RACE_PENALTY} secondes. Bats ton record !
        </p>
        <button type="button" className="btn btn-rust w-fit" disabled={busy} onClick={() => void prepare()}>
          {busy ? "L'assistant prépare la course…" : "Préparer une course"}
        </button>
        {error && <ErrorBox message={error} />}
      </div>
    );

  if (run) {
    const question = race.questions[run.index];
    return (
      <div className="grid gap-3">
        <div className="card flex flex-wrap items-center gap-4 !p-3" aria-live="polite">
          <span className="font-semibold">
            Question {run.index + 1}/{race.questions.length}
          </span>
          <span className="font-display text-2xl font-bold tabular-nums" aria-label="Chrono">
            ⏱ {formatSeconds(Math.floor(elapsed * 10) / 10)}
          </span>
          <span className="text-sm text-zinc-500">
            {run.correct} juste{run.correct > 1 ? "s" : ""} · {run.wrong} erreur{run.wrong > 1 ? "s" : ""} (+
            {RACE_PENALTY * run.wrong} s)
          </span>
        </div>
        <div className="bar" aria-hidden>
          <span style={{ width: `${(100 * run.index) / race.questions.length}%` }} />
        </div>
        <div className="card !p-4">
          <BlockView key={`${round}-${run.index}`} block={question} onAnswered={answered} />
        </div>
      </div>
    );
  }

  return (
    <div className="card grid gap-3">
      <h2 className="text-xl font-bold">🏁 Course contre la montre</h2>
      {finish && (
        <div
          className={`pop grid gap-1 ${finish.correct * 2 >= finish.total ? "panel-ok" : "panel-ko"}`}
          role="status"
        >
          {finish.record && <span className="stamp stamp-in w-fit">Nouveau record</span>}
          <p className="font-display text-2xl font-bold">
            {finish.correct}/{finish.total} en {formatSeconds(finish.seconds)}
          </p>
          <p className="text-sm">Pénalités comprises ({RACE_PENALTY} s par erreur).</p>
        </div>
      )}
      <p className="text-sm text-zinc-600 dark:text-zinc-400">
        {race.questions.length} questions éclair. Chaque erreur ajoute {RACE_PENALTY} secondes.
        {race.best &&
          ` Ton record : ${race.best.correct}/${race.best.total} en ${formatSeconds(race.best.seconds)}.`}
      </p>
      <div className="flex flex-wrap gap-2">
        <button type="button" className="btn btn-rust" onClick={start}>
          {finish ? "Rejouer" : "Partir !"}
        </button>
        <button type="button" className="btn btn-ghost" disabled={busy} onClick={() => void prepare()}>
          {busy ? "Préparation…" : "Nouvelles questions"}
        </button>
      </div>
      {error && <ErrorBox message={error} />}
    </div>
  );
}
