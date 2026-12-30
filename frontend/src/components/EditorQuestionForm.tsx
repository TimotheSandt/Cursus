"use client";

import { useState } from "react";
import { DIFFICULTY_LABELS, THEME_INFO } from "@/lib/culture";
import { type Draft, withKind } from "@/lib/editor";

/** Écrire ou modifier une question ; rien n'est enregistré avant la vérification par l'IA. */
export function EditorQuestionForm({
  initial,
  editing,
  forDaily,
  hasAi,
  busy,
  onCancel,
  onAssist,
  onSave,
}: {
  initial: Draft;
  editing: boolean;
  forDaily: boolean;
  hasAi: boolean;
  busy: boolean;
  onCancel: () => void;
  onAssist: (kind: "complete" | "fix", draft: Draft) => void;
  onSave: (draft: Draft) => void;
}) {
  const [draft, setDraft] = useState(initial);
  const set = (change: Partial<Draft>) => setDraft((d) => ({ ...d, ...change }));
  const written = draft.question.trim().length >= 8;
  const missing = draft.choices.some((c) => !c.trim()) || !draft.explanation.trim();

  return (
    <form
      className="card grid gap-4"
      aria-label={editing ? "Modifier la question" : "Écrire une question"}
      onSubmit={(e) => {
        e.preventDefault();
        onSave(draft);
      }}
    >
      <h2 className="text-xl font-bold">{editing ? "Modifier la question" : "Écrire une question"}</h2>
      <fieldset disabled={busy} className="grid gap-4">
        <div className="flex flex-wrap gap-x-5 gap-y-2" role="radiogroup" aria-label="Forme">
          {(
            [
              ["qcm", "4 choix"],
              ["vrai_faux", "Vrai ou faux"],
            ] as const
          ).map(([kind, label]) => (
            <label key={kind} className="flex items-center gap-2">
              <input
                type="radio"
                name="kind"
                checked={draft.kind === kind}
                onChange={() => setDraft((d) => withKind(d, kind))}
              />
              {label}
            </label>
          ))}
        </div>
        <label className="grid min-w-0 gap-1 text-sm">
          {draft.kind === "qcm" ? "Question" : "Affirmation"}
          <textarea
            className="input"
            rows={2}
            maxLength={300}
            value={draft.question}
            onChange={(e) => set({ question: e.target.value })}
          />
        </label>
        <div className="grid gap-2" role="radiogroup" aria-label="Bonne réponse">
          <span className="text-sm">
            {draft.kind === "qcm" ? "Choix (coche la bonne réponse)" : "Bonne réponse"}
          </span>
          {draft.choices.map((c, i) => (
            <div key={i} className="flex items-center gap-3">
              <input
                type="radio"
                name="correct"
                className="size-5 shrink-0"
                aria-label={draft.kind === "qcm" ? `Le choix ${i + 1} est la bonne réponse` : c}
                checked={draft.correct_index === i}
                onChange={() => set({ correct_index: i })}
              />
              {draft.kind === "qcm" ? (
                <input
                  className="input min-w-0 flex-1"
                  aria-label={`Choix ${i + 1}`}
                  maxLength={120}
                  value={c}
                  onChange={(e) =>
                    set({ choices: draft.choices.map((old, n) => (n === i ? e.target.value : old)) })
                  }
                />
              ) : (
                <span>{c}</span>
              )}
            </div>
          ))}
        </div>
        <label className="grid min-w-0 gap-1 text-sm">
          Explication, montrée après la réponse
          <textarea
            className="input"
            rows={3}
            maxLength={600}
            value={draft.explanation}
            onChange={(e) => set({ explanation: e.target.value })}
          />
        </label>
        <div className="grid gap-3 sm:grid-cols-2">
          <label className="grid min-w-0 gap-1 text-sm">
            Thème
            <select
              className="input min-w-0"
              value={draft.theme}
              onChange={(e) => set({ theme: e.target.value })}
            >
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
              className="input"
              value={draft.difficulty}
              onChange={(e) => set({ difficulty: Number(e.target.value) })}
            >
              {Object.entries(DIFFICULTY_LABELS).map(([n, label]) => (
                <option key={n} value={n}>
                  {label}
                </option>
              ))}
            </select>
          </label>
        </div>
        {!editing && !forDaily && (
          <label className="grid min-w-0 gap-1 text-sm">
            Sujet précis (facultatif)
            <input
              className="input"
              maxLength={120}
              value={draft.subject}
              placeholder="Les volcans, la Rome antique…"
              onChange={(e) => set({ subject: e.target.value })}
            />
            <span className="text-zinc-500">
              Avec un sujet, la question sert surtout aux parties sur ce sujet. Sans, à celles du thème.
            </span>
          </label>
        )}
        {draft.ai_helped && (
          <p className="text-sm text-zinc-500">
            L&apos;IA a écrit une partie de cette question : elle n&apos;aura pas la mention « écrite par un
            humain ».
          </p>
        )}
        <div className="flex flex-wrap gap-2">
          <button type="submit" className="btn" disabled={!hasAi || !written || missing}>
            {forDaily ? "Vérifier et mettre dans le défi" : "Vérifier et enregistrer"}
          </button>
          <button type="button" className="btn btn-ghost" onClick={onCancel}>
            Annuler
          </button>
        </div>
        <div className="grid gap-2 border-t border-zinc-200 pt-4 dark:border-zinc-800">
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              className="btn btn-ghost btn-sm"
              disabled={!hasAi || !written}
              onClick={() => onAssist("fix", draft)}
            >
              Corriger les fautes
            </button>
            <button
              type="button"
              className="btn btn-ghost btn-sm"
              disabled={!hasAi || !written || !missing}
              onClick={() => onAssist("complete", draft)}
            >
              🤖 Remplir ce qui manque
            </button>
          </div>
          <p className="text-sm text-zinc-500">
            Corriger les fautes garde la mention «&nbsp;écrite par un humain&nbsp;». Faire remplir par
            l&apos;IA l&apos;enlève.
          </p>
        </div>
      </fieldset>
    </form>
  );
}
