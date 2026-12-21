"use client";

import { useCallback, useState } from "react";
import { api, type CourseIdea, type IdeasPlace } from "@/lib/api";
import { IDEA_LABELS } from "@/lib/courseFormat";
import { placeLabel } from "@/lib/ideas";
import { useResource } from "@/lib/useResource";
import { IdeaStar, type SavedIdeas } from "./SavedIdeas";

// Montrée pendant le chargement et si l'appel échoue (même liste que le serveur).
const STARTING: CourseIdea[] = [
  "L'électricité",
  "La théorie des couleurs",
  "Les bases de Blender",
  "La mécanique newtonienne",
].map((topic) => ({ topic, kind: "depart", reason: "" }));

type Props = {
  disabled: boolean;
  onPick: (topic: string) => void;
  saved: SavedIdeas;
  /** Domaine (et discipline) de la carte : idées de ce domaine, pas d'après les cours. */
  place?: IdeasPlace | null;
};

/** Idées de sujets : tirées des cours faits et en cours (proches, un peu à côté, très à côté),
 * ou, depuis la carte du savoir, idées du domaine choisi.
 * L'étoile garde une idée pour plus tard, sans générer le cours. */
export function TopicIdeas({ disabled, onPick, saved, place = null }: Props) {
  const domain = place?.domain ?? null;
  const discipline = place?.discipline ?? null;
  const { data, setData, error } = useResource(
    useCallback(() => api.courseIdeas(false, domain ? { domain, discipline } : null), [domain, discipline]),
  );
  const [refreshing, setRefreshing] = useState(false);
  // Pendant le chargement des idées d'un domaine, rien plutôt que la liste générale.
  // Si l'appel échoue, la liste générale plutôt qu'une liste vide.
  const ideas = data?.ideas ?? (domain && !error ? [] : STARTING);

  const refresh = () => {
    setRefreshing(true);
    api
      .courseIdeas(true, domain ? { domain, discipline } : null)
      .then(setData, () => undefined)
      .finally(() => setRefreshing(false));
  };

  return (
    <div className="grid gap-1">
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <span className="text-zinc-500">
          {domain && !error
            ? `Idées en ${placeLabel({ domain, discipline })} :`
            : data?.personalized
              ? "Idées d'après tes cours :"
              : "Idées :"}
        </span>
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
