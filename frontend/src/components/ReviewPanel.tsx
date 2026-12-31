"use client";

import { useState } from "react";
import { api, type Lesson } from "@/lib/api";
import { rewriteMessage } from "@/lib/claudeApp";
import { CopyButton } from "./CopyButton";
import { ErrorBox } from "./ErrorBox";

const VERDICTS = {
  bon: "✅ Bonne leçon",
  a_ameliorer: "🛠️ À améliorer",
  a_reecrire: "⚠️ À réécrire",
} as const;
/** Ce que la relecture d'ensemble a lu d'un coup. */
const SCOPES = {
  section: "toute la section",
  niveau: "tout le niveau",
  cours: "tout le cours",
} as const;
const SEVERITY = {
  grave: "text-red-600",
  moyen: "text-amber-600",
  mineur: "text-zinc-500",
} as const;

/** Relecture de la leçon par l'IA de revue (auteur du cours seulement). */
export function ReviewPanel({ lesson, onChange }: { lesson: Lesson; onChange: (lesson: Lesson) => void }) {
  const [error, setError] = useState<string | null>(null);
  const review = lesson.review;

  const act = async (action: () => Promise<Lesson>) => {
    setError(null);
    try {
      onChange(await action());
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  };

  const rewrite = () => {
    if (
      !window.confirm("Réécrire la leçon en tenant compte de la relecture ? Le contenu actuel sera remplacé.")
    )
      return;
    void act(() => api.rewriteWithReview(lesson.id));
  };

  return (
    <section
      aria-label="Relecture par l'IA"
      className="grid gap-3 rounded-xl border border-zinc-200 p-4 text-sm dark:border-zinc-800"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-base font-semibold">🔎 Relecture par l&apos;IA</h2>
        {!lesson.reviewing && !lesson.claude_app && (
          <button
            type="button"
            onClick={() => act(() => api.reviewLesson(lesson.id))}
            className="text-indigo-600 hover:underline"
          >
            {review ? "Relire à nouveau" : "Faire relire"}
          </button>
        )}
      </div>
      {lesson.reviewing && (
        <p role="status" className="text-zinc-500">
          L&apos;IA de revue relit la leçon…
        </p>
      )}
      {error && <ErrorBox message={error} />}
      {!lesson.reviewing && lesson.review_error && (
        <ErrorBox message={`La relecture a échoué : ${lesson.review_error}`} />
      )}
      {!review && !lesson.reviewing && !lesson.review_error && (
        <p className="text-zinc-500">
          {lesson.claude_app
            ? "Pas encore relue. Ton app relit chaque leçon juste après l'avoir écrite, ou ton IA de revue le fait si tu en as choisi une dans Réglages."
            : "Pas encore relue. L'IA de revue (à choisir dans Réglages) signale les erreurs, propose des améliorations et des idées d'exercices."}
        </p>
      )}
      {review && !lesson.reviewing && (
        <>
          <p>
            <strong>{VERDICTS[review.verdict]}</strong> · {review.summary}
            {lesson.reviewed_by && (
              <span className="block text-xs text-zinc-500">
                Relue par {lesson.reviewed_by}
                {lesson.review_rewrites > 0 &&
                  ` · corrigée ${lesson.review_rewrites} fois par l'IA qui l'a écrite`}
              </span>
            )}
          </p>
          {review.overview && (
            <p className="text-zinc-600 dark:text-zinc-400">
              <strong>Sur {SCOPES[review.scope ?? "niveau"]}</strong> · {review.overview}
            </p>
          )}
          {review.issues.length > 0 && (
            <div className="grid gap-1">
              <h3 className="font-medium">Problèmes</h3>
              <ul className="grid gap-1">
                {review.issues.map((issue, i) => (
                  <li key={i}>
                    <span className={`font-medium ${SEVERITY[issue.severity]}`}>{issue.severity}</span>
                    {issue.block && <span className="text-zinc-500"> · bloc {issue.block}</span>} :{" "}
                    {issue.problem}
                    {issue.fix && <span className="block text-zinc-500">→ {issue.fix}</span>}
                  </li>
                ))}
              </ul>
            </div>
          )}
          {review.suggestions.length > 0 && (
            <div className="grid gap-1">
              <h3 className="font-medium">Suggestions</h3>
              <ul className="list-disc pl-5">
                {review.suggestions.map((s, i) => (
                  <li key={i}>{s}</li>
                ))}
              </ul>
            </div>
          )}
          {review.exercise_ideas.length > 0 && (
            <div className="grid gap-1">
              <h3 className="font-medium">Idées d&apos;exercices</h3>
              <ul className="grid gap-1">
                {review.exercise_ideas.map((idea, i) => (
                  <li key={i}>
                    🎲 <strong>{idea.title}</strong>{" "}
                    <span className="text-zinc-500">({idea.block_type})</span> : {idea.description}
                  </li>
                ))}
              </ul>
            </div>
          )}
          {lesson.claude_app ? (
            <CopyButton
              text={`${rewriteMessage(lesson)}tiens compte de la relecture : ${review.summary}`}
              label="Copier la demande de réécriture pour ton app"
              className="btn btn-ghost btn-sm w-fit"
            />
          ) : (
            <button type="button" onClick={rewrite} className="w-fit text-indigo-600 hover:underline">
              ✍️ Réécrire la leçon avec ces remarques
            </button>
          )}
        </>
      )}
    </section>
  );
}
