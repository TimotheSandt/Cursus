import type { AppSettings, FallbacksInput } from "./api";

/** Une ligne de la liste des IA de secours dans le formulaire. */
export type FallbackEntry = { connection_id: number; model: string };
export type FallbacksDraft = { entries: FallbackEntry[]; enabled: boolean; allowUp: boolean };

export function fallbacksDraft(
  settings: Pick<AppSettings, "fallbacks" | "fallback_enabled" | "fallback_up">,
): FallbacksDraft {
  return {
    entries: settings.fallbacks.map(({ connection_id, model }) => ({ connection_id, model })),
    enabled: settings.fallback_enabled,
    allowUp: settings.fallback_up,
  };
}

export function fallbacksInput(draft: FallbacksDraft): FallbacksInput {
  return { entries: draft.entries, enabled: draft.enabled, allow_up: draft.allowUp };
}

/** Déplace la ligne `index` de `delta` places (-1 : plus haut), sans sortir de la liste. */
export function moveEntry<T>(entries: T[], index: number, delta: number): T[] {
  const target = index + delta;
  if (index < 0 || index >= entries.length || target < 0 || target >= entries.length) return entries;
  const out = [...entries];
  [out[index], out[target]] = [out[target], out[index]];
  return out;
}

/** Ajoute une IA en bas de la liste ; une IA déjà présente n'est pas ajoutée deux fois. */
export function addEntry(entries: FallbackEntry[], entry: FallbackEntry): FallbackEntry[] {
  const model = entry.model.trim();
  if (!model || entries.some((e) => e.connection_id === entry.connection_id && e.model === model)) {
    return entries;
  }
  return [...entries, { connection_id: entry.connection_id, model }];
}

/**
 * Ordre d'essai quand l'IA `current` échoue (comme le serveur) : les IA plus bas dans la liste,
 * puis, si `allowUp`, celles plus haut, de la plus proche à la plus lointaine.
 */
export function fallbackOrder<T>(ranking: T[], current: number, allowUp: boolean): T[] {
  if (current < 0) return [...ranking];
  const below = ranking.slice(current + 1);
  const above = ranking.slice(0, current).reverse();
  return allowUp ? [...below, ...above] : below;
}

/** Pastilles des rôles et des assistants, dans l'ordre de la grille des IA. */
const BADGES: { kind: "role" | "use"; name: string; label: string }[] = [
  { kind: "role", name: "main", label: "🧠 principale" },
  { kind: "role", name: "light", label: "🪶 économique" },
  { kind: "role", name: "review", label: "🔎 revue" },
  { kind: "use", name: "coach", label: "🎓 révision" },
  { kind: "use", name: "assistant", label: "💬 assistant" },
];

/**
 * Ce qui utilise l'IA d'une ligne (connexion + modèle) : rôles et assistants. Un choix sans
 * modèle prend celui de la connexion.
 */
export function badgesOn(
  settings: Pick<AppSettings, "roles" | "uses" | "connections">,
  connectionId: number,
  model: string,
): string[] {
  const base = settings.connections.find((c) => c.id === connectionId)?.model;
  return BADGES.filter(({ kind, name }) => {
    const choice =
      kind === "role"
        ? settings.roles[name as keyof AppSettings["roles"]]
        : settings.uses[name as keyof AppSettings["uses"]];
    return choice?.connection_id === connectionId && (choice.model || base) === model;
  }).map((b) => b.label);
}
