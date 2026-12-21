import { DOMAIN_LABELS, type Domain, type IdeasPlace, type SavedIdea } from "./api";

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

function isDomain(key: string | null): key is Domain {
  return key !== null && Object.hasOwn(DOMAIN_LABELS, key);
}

/** Page de création depuis la carte : elle propose des idées de ce domaine (et discipline). */
export function newCourseHref(domain: string, discipline?: string | null): string {
  if (!isDomain(domain)) return "/nouveau";
  const params = new URLSearchParams({ domaine: domain });
  if (discipline) params.set("discipline", discipline);
  return `/nouveau?${params.toString()}`;
}

/** Domaine (et discipline) demandés à la page de création ; null : idées d'après les cours. */
export function placeFromParams(params: { get(name: string): string | null }): IdeasPlace | null {
  const domain = params.get("domaine");
  if (!isDomain(domain)) return null;
  const discipline = params.get("discipline")?.trim().slice(0, 100) || null;
  return { domain, discipline };
}

/** Titre de la liste d'idées d'un domaine : « Idées en Sciences › Physique : ». */
export function placeLabel(place: IdeasPlace): string {
  const domain = isDomain(place.domain) ? DOMAIN_LABELS[place.domain] : place.domain;
  return place.discipline ? `${domain} › ${place.discipline}` : domain;
}
