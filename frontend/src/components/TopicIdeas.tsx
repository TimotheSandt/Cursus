"use client";

import { useCallback, useState } from "react";
import { api, type CourseIdea } from "@/lib/api";
import { IDEA_LABELS } from "@/lib/courseFormat";
import { useResource } from "@/lib/useResource";
import { IdeaStar, type SavedIdeas } from "./SavedIdeas";

// Montrée pendant le chargement et si l'appel échoue (même liste que le serveur).
const STARTING: CourseIdea[] = [
  "L'électricité",
  "La théorie des couleurs",
  "Les bases de Blender",
  "La mécanique newtonienne",
].map((topic) => ({ topic, kind: "depart", reason: "" }));

type Props = { disabled: boolean; onPick: (topic: string) => void; saved: SavedIdeas };

/** Idées de sujets : tirées des cours faits et en cours (proches, un peu à côté, très à côté).
 * L'étoile garde une idée pour plus tard, sans générer le cours. */
export function TopicIdeas({ disabled, onPick, saved }: Props) {
  const { data, setData } = useResource(useCallback(() => api.courseIdeas(), []));
  const [refreshing, setRefreshing] = useState(false);
  const ideas = data?.ideas ?? STARTING;

  const refresh = () => {
    setRefreshing(true);
    api
      .courseIdeas(true)
      .then(setData, () => undefined)
      .finally(() => setRefreshing(false));
  };

  return (
    <div className="grid gap-1">
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <span className="text-zinc-500">{data?.personalized ? "Idées d'après tes cours :" : "Idées :"}</span>
        {ideas.map((idea) => {
          const label = IDEA_LABELS[idea.kind];
          return (
            <span key={idea.topic} className="inline-flex items-center">
              <button
                type="button"
                disabled={disabled}
                title={idea.reason || undefined}
                onClick={() => onPick(idea.topic)}
                className="chip hover:border-indigo-400"
              >
                {idea.topic}
                {label && <span className="ml-1 text-xs text-zinc-500">· {label}</span>}
              </button>
              <IdeaStar
                topic={idea.topic}
                saved={saved.isSaved(idea.topic)}
                disabled={disabled}
                onToggle={() => saved.toggle({ topic: idea.topic, reason: idea.reason, source: "creation" })}
              />
            </span>
          );
        })}
        {data?.personalized && (
          <button
            type="button"
            disabled={disabled || refreshing}
            onClick={refresh}
            className="text-indigo-600 hover:underline disabled:text-zinc-400"
          >
            {refreshing ? "Recherche…" : "↻ D'autres idées"}
          </button>
        )}
      </div>
      {data?.error && <p className="text-xs text-zinc-500">{data.error}</p>}
    </div>
  );
}
