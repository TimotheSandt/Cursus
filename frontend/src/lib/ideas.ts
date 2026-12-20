import type { SavedIdea } from "./api";

/** Sujet normalisé, comme le serveur : « Les  Fractales » et « les fractales » sont la même idée. */
export function topicKey(topic: string): string {
  return topic.split(/\s+/).filter(Boolean).join(" ").toLocaleLowerCase("fr");
}

/** Idée gardée sur ce sujet, s'il y en a une. */
export function findSaved(ideas: SavedIdea[] | null, topic: string): SavedIdea | undefined {
  const key = topicKey(topic);
  return key ? ideas?.find((i) => topicKey(i.topic) === key) : undefined;
}

/** Ajoute (en tête) ou remplace une idée dans la liste, sans doublon. */
export function withIdea(ideas: SavedIdea[] | null, idea: SavedIdea): SavedIdea[] {
  return [idea, ...(ideas ?? []).filter((i) => i.id !== idea.id)];
}

export const SOURCE_LABELS: Record<SavedIdea["source"], string> = {
  creation: "idée proposée",
  culture: "Culture G",
  manuel: "",
};

/** Raison gardée avec une idée venue de Culture G : la question qui l'a inspirée. */
export function cultureReason(question: string): string {
  const text = `Question de Culture G : ${question}`;
  return text.length > 300 ? `${text.slice(0, 299)}…` : text;
}
