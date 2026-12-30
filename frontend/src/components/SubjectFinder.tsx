"use client";

import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";
import { type CultureSubject, playable } from "@/lib/culture";
import { useResource } from "@/lib/useResource";

/** Taper un sujet précis, ou en choisir un qui existe déjà (CUL-21). */
export function SubjectFinder({
  ready,
  hasAi,
  disabled,
  preparing,
  onPlay,
}: {
  /** Sujets proposés tant que rien n'est tapé. */
  ready: CultureSubject[];
  hasAi: boolean;
  disabled: boolean;
  preparing: boolean;
  onPlay: (subject: string) => void;
}) {
  const [subject, setSubject] = useState("");
  const [all, setAll] = useState(false);
  const typed = subject.trim();
  const [query, setQuery] = useState("");
  // Cherche quand on s'arrête de taper.
  useEffect(() => {
    const timer = setTimeout(() => setQuery(typed), 250);
    return () => clearTimeout(timer);
  }, [typed]);
  const searching = all || query.length >= 2;
  const { data } = useResource(
    useCallback(() => (searching ? api.searchSubjects(query) : Promise.resolve(null)), [searching, query]),
  );
  const shown = searching ? (data?.subjects ?? []) : ready;

  return (
    <div className="grid gap-3">
      <form
        className="flex flex-wrap gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          if (typed.length >= 2) onPlay(typed);
        }}
      >
        <input
          type="search"
          className="input min-w-0 flex-1 basis-60"
          value={subject}
          maxLength={120}
          onChange={(e) => setSubject(e.target.value)}
          placeholder="Les volcans, la Rome antique, les échecs…"
          aria-label="Sujet du quiz"
        />
        <button type="submit" className="btn" disabled={disabled || typed.length < 2}>
          {preparing ? "Préparation…" : "Jouer"}
        </button>
      </form>
      <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Sujets existants">
        <span className="text-sm text-zinc-500" role="status">
          {!searching
            ? shown.length > 0 && "Quiz prêts :"
            : data && data.total === 0
              ? hasAi && query
                ? "Aucun sujet existant à ce nom : l'IA écrira les questions."
                : "Aucun sujet trouvé."
              : data &&
                `${data.total} sujet${data.total > 1 ? "s" : ""} existant${data.total > 1 ? "s" : ""} :`}
        </span>
        {shown.map((s) => (
          <button
            key={s.subject}
            type="button"
            className="chip max-w-full text-left break-words"
            disabled={disabled || !playable(s, hasAi)}
            title={`${s.questions} question${s.questions > 1 ? "s" : ""}, dont ${s.unseen} jamais vue${s.unseen > 1 ? "s" : ""}`}
            onClick={() => onPlay(s.subject)}
          >
            {s.subject}
            {s.unseen === 0 && " ✓"}
          </button>
        ))}
        {searching && data && data.total > shown.length && (
          <span className="text-sm text-zinc-500">
            et {data.total - shown.length} autres : tape un mot pour les trouver.
          </span>
        )}
        <button
          type="button"
          className="text-sm underline"
          aria-expanded={all}
          onClick={() => setAll((a) => !a)}
        >
          {all ? "Réduire" : "Voir tous les sujets"}
        </button>
      </div>
      <p className="text-sm text-zinc-500">
        L&apos;IA corrige le nom du sujet. Ses questions servent ensuite à tout le monde.
      </p>
    </div>
  );
}
