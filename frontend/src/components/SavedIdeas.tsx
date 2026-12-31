"use client";

import Link from "next/link";
import { useCallback, useState } from "react";
import { api, type SavedIdea, type SavedIdeaInput } from "@/lib/api";
import { courseLink } from "@/lib/culture";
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
  className = "px-1",
}: {
  topic: string;
  saved: boolean;
  disabled?: boolean;
  onToggle: () => void;
  /** Marge autour de l'étoile (zone à toucher). */
  className?: string;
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
      className={`rounded-full text-base leading-none ${className} ${saved ? "text-amber-500" : "text-zinc-400 hover:text-amber-500"}`}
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

/** Cours proposés après une question (Culture G) : liens discrets, une étoile garde le sujet. */
export function CourseSuggestions(props: {
  topics: string[];
  reason: string;
  source: SavedIdeaInput["source"];
}) {
  return <CourseTopics {...props} saved={useSavedIdeas()} />;
}

/** Pareil dans une liste : les idées gardées (`saved`) ne sont chargées qu'une fois pour toutes. */
export function CourseTopics({
  topics,
  reason,
  source,
  saved,
}: {
  topics: string[];
  reason: string;
  source: SavedIdeaInput["source"];
  saved: SavedIdeas;
}) {
  const [busy, setBusy] = useState(false);
  if (topics.length === 0) return null;
  const toggle = (topic: string) => {
    setBusy(true);
    saved.toggle({ topic, reason, source }).finally(() => setBusy(false));
  };
  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-zinc-600 dark:text-zinc-400">
      <span>📚 En faire un cours :</span>
      {topics.map((topic) => (
        <span key={topic} className="inline-flex items-center gap-1">
          <Link href={courseLink(topic)} className="underline-offset-2 hover:underline">
            {topic}
          </Link>
          <IdeaStar
            topic={topic}
            saved={saved.isSaved(topic)}
            disabled={busy || (saved.ideas === null && !saved.error)}
            onToggle={() => toggle(topic)}
            className="p-2"
          />
        </span>
      ))}
      {saved.error && <span className="text-red-600">{saved.error}</span>}
    </div>
  );
}
