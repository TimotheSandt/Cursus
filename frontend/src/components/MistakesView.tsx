"use client";

import Link from "next/link";
import { useCallback, useState } from "react";
import { api, type Mistake, type MistakeBook, type Reward } from "@/lib/api";
import { dueLabel, expectedAnswer, exercisePrompt, notifyLearning } from "@/lib/learning";
import { useResource } from "@/lib/useResource";
import { BlockView } from "./blocks/BlockView";
import { LessonIdProvider } from "./blocks/LessonContext";
import { ErrorBox } from "./ErrorBox";
import { RevisionTabs } from "./RevisionTabs";
import { Markdown } from "./blocks/Markdown";

type Tab = "due" | "later" | "fixed";
const TABS: { id: Tab; label: string }[] = [
  { id: "due", label: "À revoir aujourd'hui" },
  { id: "later", label: "Plus tard" },
  { id: "fixed", label: "Corrigées" },
];

/** Carnet d'erreurs (maquette M13) : revenir sur ses erreurs, sans rien perdre. */
export function MistakesView() {
  const { data, error, reload } = useResource(useCallback(() => api.getMistakes(), []));
  const [tab, setTab] = useState<Tab>("due");
  const [course, setCourse] = useState<number | "all">("all");
  const [session, setSession] = useState<Mistake[] | null>(null);

  if (error) return <ErrorBox message={error} onRetry={reload} />;
  if (!data) return <p className="text-zinc-500">Chargement…</p>;

  if (session)
    return (
      <ReviewSession
        mistakes={session}
        onDone={() => {
          setSession(null);
          reload();
        }}
      />
    );

  const counts = { due: data.due.length, later: data.later.length, fixed: data.fixed_total };
  const courses = uniqueCourses(data);
  const shown = data[tab].filter((m) => course === "all" || m.course_id === course);
  const dueShown = data.due.filter((m) => course === "all" || m.course_id === course);
  // Jour local (AAAA-MM-JJ), comme le fuseau par défaut du serveur.
  const today = new Date().toLocaleDateString("sv-SE");

  return (
    <>
      <RevisionTabs current="erreurs" />
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div className="grid gap-1">
          <p className="eyebrow">Revenir sur ses erreurs</p>
          <h1 className="text-4xl font-bold">Carnet d&apos;erreurs</h1>
        </div>
        {dueShown.length > 0 && (
          <button type="button" className="btn btn-rust" onClick={() => setSession(dueShown)}>
            Revoir les {dueShown.length} du jour
          </button>
        )}
      </header>

      <div className="flex flex-wrap items-center gap-2">
        {TABS.map((t) => (
          <button
            key={t.id}
            type="button"
            className="chip"
            aria-pressed={tab === t.id}
            onClick={() => setTab(t.id)}
          >
            {t.label} · {counts[t.id]}
          </button>
        ))}
        {courses.length > 1 && (
          <select
            className="input ml-auto w-auto"
            aria-label="Cours"
            value={course}
            onChange={(e) => setCourse(e.target.value === "all" ? "all" : Number(e.target.value))}
          >
            <option value="all">Tous les cours</option>
            {courses.map(([id, title]) => (
              <option key={id} value={id}>
                {title}
              </option>
            ))}
          </select>
        )}
      </div>

      <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_300px]">
        <section className="grid content-start gap-3" aria-label="Erreurs">
          {shown.length === 0 && (
            <p className="card text-zinc-500">
              {tab === "due"
                ? "Rien à revoir aujourd'hui. Les exercices ratés arrivent ici le lendemain."
                : tab === "later"
                  ? "Aucune erreur programmée plus tard."
                  : "Aucune erreur corrigée pour l'instant."}
            </p>
          )}
          {shown.map((m) => (
            <MistakeCard key={m.id} mistake={m} today={today} />
          ))}
          {tab === "fixed" && data.fixed_total > data.fixed.length && (
            <p className="text-sm text-zinc-500">Les {data.fixed.length} plus récentes sont affichées.</p>
          )}
        </section>
        <aside className="grid content-start gap-4">
          {data.by_notion.length > 0 && (
            <div className="card grid gap-2">
              <h2 className="text-lg font-bold">Pourquoi je me trompe</h2>
              <p className="text-sm text-zinc-500">Les notions où tes erreurs se regroupent :</p>
              <ul className="grid gap-1 text-sm">
                {data.by_notion.map((n) => (
                  <li key={n.notion} className="flex justify-between gap-2">
                    <span>{n.notion}</span>
                    <span className="tag tag-rust">{n.count} fois</span>
                  </li>
                ))}
              </ul>
            </div>
          )}
          <div className="card grid gap-2">
            <h2 className="text-lg font-bold">Comment ça revient</h2>
            <p className="text-sm">demain → 3 jours → corrigée</p>
            <p className="text-sm text-zinc-500">
              Une erreur juste deux fois de suite passe en « corrigée ». Fausse : elle revient demain.
            </p>
            <p className="note-hand">Se tromper, c&apos;est la moitié du chemin. Ici, ça ne coûte rien.</p>
          </div>
        </aside>
      </div>
    </>
  );
}

function uniqueCourses(book: MistakeBook): [number, string][] {
  const found = new Map<number, string>();
  for (const m of [...book.due, ...book.later, ...book.fixed]) found.set(m.course_id, m.course_title);
  return [...found.entries()];
}

function MistakeCard({ mistake: m, today }: { mistake: Mistake; today: string }) {
  const expected = expectedAnswer(m.block);
  return (
    <article className="card grid gap-2">
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <Link href={`/lessons/${m.lesson_id}`} className="font-semibold text-indigo-600">
          {m.course_title} · {m.lesson_title}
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
          <p className="text-emerald-700">Juste : {expected}</p>
        </details>
      )}
    </article>
  );
}

/** Révision des erreurs du jour, une par une : on refait l'exercice. */
function ReviewSession({ mistakes, onDone }: { mistakes: Mistake[]; onDone: () => void }) {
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
          Retour au carnet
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
