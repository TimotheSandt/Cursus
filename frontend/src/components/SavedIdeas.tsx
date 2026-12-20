"use client";

import { useCallback, useState } from "react";
import { api, type SavedIdea, type SavedIdeaInput } from "@/lib/api";
import { findSaved, SOURCE_LABELS, withIdea } from "@/lib/ideas";
import { useResource } from "@/lib/useResource";

export type SavedIdeas = {
  ideas: SavedIdea[] | null;
  error: string | null;
  isSaved: (topic: string) => boolean;
  /** Garde l'idée, ou la retire si elle l'est déjà. */
  toggle: (idea: SavedIdeaInput) => Promise<void>;
  remove: (idea: SavedIdea) => Promise<void>;
};

/** Idées de cours gardées pour plus tard (« Intéressant »), sans rien générer. */
export function useSavedIdeas(): SavedIdeas {
  const { data, setData, error: loadError } = useResource(useCallback(() => api.savedIdeas(), []));
  const [error, setError] = useState<string | null>(null);

  const remove = async (idea: SavedIdea) => {
    setError(null);
    try {
      await api.deleteIdea(idea.id);
      setData((previous) => (previous ?? []).filter((i) => i.id !== idea.id));
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  };

  const toggle = async (input: SavedIdeaInput) => {
    const found = findSaved(data, input.topic);
    if (found) return remove(found);
    setError(null);
    try {
      const added = await api.saveIdea(input);
      setData((previous) => withIdea(previous, added));
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  };

  return {
    ideas: data,
    error: error ?? loadError,
    isSaved: (topic) => Boolean(findSaved(data, topic)),
    toggle,
    remove,
  };
}

/** Étoile à côté d'une idée proposée : la garder pour plus tard, ou la retirer. */
export function IdeaStar({
  topic,
  saved,
  disabled,
  onToggle,
}: {
  topic: string;
  saved: boolean;
  disabled?: boolean;
  onToggle: () => void;
}) {
  return (
    <button
      type="button"
      disabled={disabled}
      onClick={onToggle}
      aria-pressed={saved}
      aria-label={
        saved ? `Retirer « ${topic} » des idées intéressantes` : `Garder « ${topic} » pour plus tard`
      }
      title={saved ? "Gardée pour plus tard (clic : retirer)" : "Intéressant : garder pour plus tard"}
      className={`rounded-full px-1 text-base leading-none ${saved ? "text-amber-500" : "text-zinc-400 hover:text-amber-500"}`}
    >
      {saved ? "★" : "☆"}
    </button>
  );
}

/** Liste des idées gardées : un clic remplit le sujet, ✕ retire l'idée. */
export function SavedIdeasList({
  saved,
  disabled,
  onPick,
}: {
  saved: SavedIdeas;
  disabled: boolean;
  onPick: (topic: string) => void;
}) {
  const ideas = saved.ideas ?? [];
  if (ideas.length === 0 && !saved.error) return null;
  return (
    <div className="grid gap-2 rounded-2xl border-[1.5px] border-amber-200 bg-amber-50 p-3 text-sm dark:border-amber-700/60 dark:bg-amber-900/15">
      <p className="font-bold">
        ★ Idées intéressantes, gardées pour plus tard{ideas.length ? ` (${ideas.length})` : ""}
      </p>
      {ideas.length > 0 && (
        <ul className="flex flex-wrap gap-2">
          {ideas.map((idea) => {
            const from = SOURCE_LABELS[idea.source];
            return (
              <li key={idea.id} className="chip">
                <button
                  type="button"
                  disabled={disabled}
                  onClick={() => onPick(idea.topic)}
                  title={idea.reason || "Choisir ce sujet"}
                  className="hover:underline"
                >
                  {idea.topic}
                  {from && <span className="ml-1 text-xs font-normal text-zinc-500">· {from}</span>}
                </button>
                <button
                  type="button"
                  disabled={disabled}
                  onClick={() => saved.remove(idea)}
                  aria-label={`Retirer « ${idea.topic} »`}
                  className="text-zinc-400 hover:text-red-600"
                >
                  ✕
                </button>
              </li>
            );
          })}
        </ul>
      )}
      <p className="text-xs text-zinc-500">
        Clique une idée pour la choisir comme sujet ; elle quitte la liste quand le cours est créé.
      </p>
      {saved.error && <p className="text-xs text-red-600">{saved.error}</p>}
    </div>
  );
}

/** Boutons « Intéressant » (Culture G…) : gardent un ou plusieurs sujets pour un futur cours. */
export function KeepIdeaButtons({
  topics,
  reason,
  source,
}: {
  topics: string[];
  reason: string;
  source: SavedIdeaInput["source"];
}) {
  const saved = useSavedIdeas();
  const [busy, setBusy] = useState<string | null>(null);
  if (topics.length === 0) return null;
  const click = (topic: string) => {
    setBusy(topic);
    saved.toggle({ topic, reason, source }).finally(() => setBusy(null));
  };
  const several = topics.length > 1;
  return (
    <div className="flex flex-wrap items-center gap-2">
      {several && <span className="text-sm text-zinc-500">Pour plus tard :</span>}
      {topics.map((topic) => {
        const isSaved = saved.isSaved(topic);
        const label = several ? topic : isSaved ? "Cours gardé pour plus tard" : "Cours pour plus tard";
        return (
          <button
            key={topic}
            type="button"
            className="btn btn-ghost btn-sm"
            disabled={busy !== null || (saved.ideas === null && !saved.error)}
            onClick={() => click(topic)}
            aria-pressed={isSaved}
            aria-label={
              isSaved ? `Retirer « ${topic} » des idées intéressantes` : `Garder « ${topic} » pour plus tard`
            }
            title={
              isSaved
                ? "Clic : retirer des idées gardées"
                : "Garder ce sujet pour un cours plus tard, sans le générer"
            }
          >
            {isSaved ? "★" : "☆"} {label}
          </button>
        );
      })}
      {saved.error && <span className="text-sm text-red-600">{saved.error}</span>}
    </div>
  );
}
