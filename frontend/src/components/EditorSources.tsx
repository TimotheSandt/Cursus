"use client";

import { type ReactNode, useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";
import { bankCost, DIFFICULTY_LABELS, THEME_INFO } from "@/lib/culture";
import type { Editor, EditorQuestion } from "@/lib/editor";
import { useResource } from "@/lib/useResource";
import { EditorQuestionCard, SmallButton } from "./EditorQuestionCard";
import { ErrorBox } from "./ErrorBox";

const PAGE = 20;

/** Demande des questions à l'IA, sur un sujet précis ou un thème. */
export function EditorAsk({
  cost,
  busy,
  onAsk,
}: {
  cost: Pick<Editor, "cost_usd" | "included_usd">;
  busy: boolean;
  onAsk: (request: { subject?: string; theme?: string; difficulty?: number }) => void;
}) {
  const [subject, setSubject] = useState("");
  const [theme, setTheme] = useState("");
  const [difficulty, setDifficulty] = useState("");
  const about = subject.trim();
  return (
    <form
      className="card grid gap-4"
      aria-label="Demander à l'IA"
      onSubmit={(e) => {
        e.preventDefault();
        onAsk({
          ...(about ? { subject: about } : theme && { theme }),
          ...(difficulty && { difficulty: Number(difficulty) }),
        });
      }}
    >
      <label className="grid min-w-0 gap-1 text-sm">
        Sujet précis (facultatif)
        <input
          className="input"
          value={subject}
          maxLength={120}
          onChange={(e) => setSubject(e.target.value)}
          placeholder="Les volcans, la Rome antique, les échecs…"
        />
      </label>
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="grid min-w-0 gap-1 text-sm">
          Thème
          <select
            className="input"
            value={about ? "" : theme}
            disabled={!!about}
            onChange={(e) => setTheme(e.target.value)}
          >
            <option value="">{about ? "Celui du sujet" : "Tous les thèmes"}</option>
            {Object.entries(THEME_INFO).map(([code, t]) => (
              <option key={code} value={code}>
                {t.icon} {t.label}
              </option>
            ))}
          </select>
        </label>
        <label className="grid min-w-0 gap-1 text-sm">
          Difficulté
          <select
            className="input min-w-0"
            value={difficulty}
            onChange={(e) => setDifficulty(e.target.value)}
          >
            <option value="">Toutes</option>
            {Object.entries(DIFFICULTY_LABELS).map(([n, label]) => (
              <option key={n} value={n}>
                {label}
              </option>
            ))}
          </select>
        </label>
      </div>
      <div className="flex flex-wrap items-center gap-3">
        <button type="submit" className="btn" disabled={busy || about.length === 1}>
          Proposer des questions
        </button>
        <p className="text-sm text-zinc-500">
          Jusqu&apos;à 12 questions vérifiées, tu choisis ensuite. Avec ton IA :{" "}
          {bankCost({ count: 12, ...cost })}.
        </p>
      </div>
    </form>
  );
}

/** Questions de la banque, ou seulement celles que j'ai écrites (`mine`). */
export function EditorSearch({
  mine = false,
  action,
}: {
  mine?: boolean;
  action: (q: EditorQuestion) => ReactNode;
}) {
  const [typed, setTyped] = useState("");
  const [query, setQuery] = useState("");
  const [theme, setTheme] = useState("");
  const [offset, setOffset] = useState(0);
  useEffect(() => {
    const timer = setTimeout(() => {
      setQuery(typed.trim());
      setOffset(0);
    }, 300);
    return () => clearTimeout(timer);
  }, [typed]);
  const { data, error, reload } = useResource(
    useCallback(() => api.editorQuestions({ mine, theme, q: query, offset }), [mine, theme, query, offset]),
  );
  return (
    <section className="grid min-w-0 gap-3" aria-label={mine ? "Mes questions" : "Questions de la banque"}>
      <div className="grid gap-3 sm:grid-cols-[minmax(0,1fr)_auto]">
        <input
          type="search"
          className="input"
          aria-label="Chercher dans les questions"
          placeholder={mine ? "Chercher dans mes questions" : "Chercher un mot, un sujet, une réponse"}
          value={typed}
          onChange={(e) => setTyped(e.target.value)}
        />
        <select
          className="input"
          aria-label="Thème"
          value={theme}
          onChange={(e) => {
            setTheme(e.target.value);
            setOffset(0);
          }}
        >
          <option value="">Tous les thèmes</option>
          {Object.entries(THEME_INFO).map(([code, t]) => (
            <option key={code} value={code}>
              {t.label}
            </option>
          ))}
        </select>
      </div>
      {error && <ErrorBox message={error} onRetry={reload} />}
      {data && (
        <p className="text-sm text-zinc-500" role="status">
          {data.total === 0
            ? mine && !query && !theme
              ? "Tu n'as pas encore écrit de question."
              : "Aucune question trouvée."
            : `${data.total} question${data.total > 1 ? "s" : ""}`}
        </p>
      )}
      <ul className="grid gap-3">
        {data?.questions.map((q) => (
          <li key={q.id} className="card !p-4">
            <EditorQuestionCard question={q}>{action(q)}</EditorQuestionCard>
          </li>
        ))}
      </ul>
      {data && data.total > PAGE && (
        <div className="flex items-center gap-3">
          <SmallButton disabled={offset === 0} onClick={() => setOffset((o) => Math.max(0, o - PAGE))}>
            Précédentes
          </SmallButton>
          <span className="text-sm text-zinc-500">
            {offset + 1} à {offset + data.questions.length}
          </span>
          <SmallButton disabled={offset + PAGE >= data.total} onClick={() => setOffset((o) => o + PAGE)}>
            Suivantes
          </SmallButton>
        </div>
      )}
    </section>
  );
}
