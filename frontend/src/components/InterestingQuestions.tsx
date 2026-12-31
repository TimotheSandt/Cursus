"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";
import { type InterestingQuestion, interestingThemes, type Rating, THEME_INFO } from "@/lib/culture";
import { cultureReason } from "@/lib/ideas";
import { useResetOnHide, useResource } from "@/lib/useResource";
import { ErrorBox } from "./ErrorBox";
import { HumanTag } from "./HumanTag";
import { CourseTopics, useSavedIdeas } from "./SavedIdeas";
import { TriviaExplanation } from "./TriviaExplanation";

const PAGE = 20;

/** Questions notées « Intéressant », à relire avec leur explication (CUL-28). */
export function InterestingQuestions() {
  const [typed, setTyped] = useState("");
  const [query, setQuery] = useState("");
  const [theme, setTheme] = useState("");
  const [limit, setLimit] = useState(PAGE);
  // Cherche quand on s'arrête de taper.
  useEffect(() => {
    const timer = setTimeout(() => setQuery(typed.trim()), 250);
    return () => clearTimeout(timer);
  }, [typed]);
  const { data, error, loading, reload } = useResource(
    useCallback(() => api.getInteresting({ q: query, theme, limit }), [query, theme, limit]),
  );
  const ideas = useSavedIdeas();
  // Retirées pendant cette visite : elles restent affichées, pour pouvoir se raviser.
  const [removed, setRemoved] = useState<ReadonlySet<number>>(new Set());
  useResetOnHide(() => setRemoved(new Set()));

  if (error) return <ErrorBox message={error} onRetry={reload} />;
  if (!data) return <p className="text-zinc-500">Chargement…</p>;

  const themes = interestingThemes(data.themes);
  const none = Object.keys(data.themes).length === 0;
  const pick = (code: string) => {
    setTheme(code);
    setLimit(PAGE);
  };

  return (
    <>
      <header className="grid gap-1">
        <Link href="/culture" className="text-sm font-semibold text-indigo-600 dark:text-indigo-300">
          ← Culture G
        </Link>
        <h1 className="text-4xl font-bold">Questions intéressantes</h1>
        <p className="text-zinc-600 dark:text-zinc-300">
          Celles que tu as notées « 🤩 Intéressant », les dernières d&apos;abord.
        </p>
      </header>

      {none ? (
        <p className="card">
          Rien pour l&apos;instant. Après ta réponse à une question, choisis « 🤩 Intéressant » : elle
          t&apos;attendra ici avec son explication.
        </p>
      ) : (
        <>
          <div className="grid gap-3">
            <input
              type="search"
              className="input"
              value={typed}
              maxLength={120}
              onChange={(e) => {
                setTyped(e.target.value);
                setLimit(PAGE);
              }}
              placeholder="Chercher un mot : volcan, Napoléon, jazz…"
              aria-label="Chercher dans mes questions intéressantes"
            />
            {(themes.length > 0 || theme !== "") && (
              <div className="flex flex-wrap gap-2" role="group" aria-label="Thème">
                <ThemeChip label="Tous" active={theme === ""} onClick={() => pick("")} />
                {themes.map(({ code, count }) => {
                  const info = THEME_INFO[code];
                  return (
                    <ThemeChip
                      key={code}
                      label={`${info ? `${info.icon} ${info.label}` : code} (${count})`}
                      active={theme === code}
                      onClick={() => pick(code)}
                    />
                  );
                })}
              </div>
            )}
          </div>
          <p className="text-sm text-zinc-500" role="status">
            {data.total === 0
              ? "Aucune question trouvée."
              : `${data.total} question${data.total > 1 ? "s" : ""}`}
          </p>
          <ul className="grid gap-4">
            {data.questions.map((q) => (
              <QuestionItem
                key={q.id}
                question={q}
                ideas={ideas}
                removed={removed.has(q.id)}
                onRated={(rating) =>
                  setRemoved((ids) => {
                    const next = new Set(ids);
                    if (rating === null) next.add(q.id);
                    else next.delete(q.id);
                    return next;
                  })
                }
              />
            ))}
          </ul>
          {data.total > data.questions.length && (
            <button
              type="button"
              className="btn btn-ghost w-fit"
              disabled={loading}
              onClick={() => setLimit((n) => n + PAGE)}
            >
              Voir plus
            </button>
          )}
        </>
      )}
    </>
  );
}

function ThemeChip({ label, active, onClick }: { label: string; active: boolean; onClick: () => void }) {
  return (
    <button
      type="button"
      aria-pressed={active}
      className={`btn btn-sm ${active ? "" : "btn-ghost"}`}
      onClick={onClick}
    >
      {label}
    </button>
  );
}

function QuestionItem({
  question: q,
  ideas,
  removed,
  onRated,
}: {
  question: InterestingQuestion;
  ideas: ReturnType<typeof useSavedIdeas>;
  removed: boolean;
  onRated: (rating: Rating | null) => void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const theme = THEME_INFO[q.theme];
  const toggle = () => {
    const rating = removed ? "interessant" : null;
    setBusy(true);
    setError(null);
    api
      .rateQuestion(q.id, rating)
      .then(
        () => onRated(rating),
        (e: unknown) => setError(e instanceof Error ? e.message : String(e)),
      )
      .finally(() => setBusy(false));
  };
  return (
    <li className="card grid gap-3">
      <div className="flex flex-wrap items-center gap-2 text-sm text-zinc-500">
        {theme && (
          <span className="tag">
            {theme.icon} {theme.label}
          </span>
        )}
        {q.human && <HumanTag />}
        <button type="button" className="ml-auto text-sm underline" disabled={busy} onClick={toggle}>
          {removed ? "Remettre dans la liste" : "Retirer de la liste"}
        </button>
      </div>
      <div className={`grid gap-3 ${removed ? "opacity-50" : ""}`}>
        <h2 className="font-display text-xl leading-snug font-bold">{q.question}</h2>
        <p className="font-semibold">Réponse : {q.choices[q.correct_index]}</p>
        {q.withdrawn && (
          <p className="panel-ko text-sm">
            Cette question a été retirée des quiz depuis : l&apos;info est peut-être fausse.
          </p>
        )}
        {q.explanation && <TriviaExplanation text={q.explanation} highlight={q.highlight} />}
        <CourseTopics topics={q.topics} reason={cultureReason(q.question)} source="culture" saved={ideas} />
      </div>
      {error && <p className="text-sm text-red-600">{error}</p>}
    </li>
  );
}
