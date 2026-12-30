import type { AIHolder, AppSettings, FallbacksInput } from "./api";

/** Une IA de la liste ; `id` ne change pas quand on change son modèle. */
export type AILine = { id: string; connection_id: number; model: string; roles: AIHolder[] };
export type AIListDraft = { lines: AILine[]; enabled: boolean; allowUp: boolean };

/** Rôles et assistants à donner aux IA de la liste, dans l'ordre affiché. */
export const AI_HOLDERS: { name: AIHolder; icon: string; label: string; help: string; none: string }[] = [
  {
    name: "main",
    icon: "🧠",
    label: "principale",
    help: "Écrit le plan, l'examen final et les leçons qui ne vont pas à l'économique. Répond aussi dans le tuteur.",
    none: "Automatique",
  },
  {
    name: "light",
    icon: "🪶",
    label: "économique",
    help: "Écrit les leçons et tests des modules simples, pour dépenser moins.",
    none: "Aucune : tout par l'IA principale",
  },
  {
    name: "review",
    icon: "🔎",
    label: "revue",
    help: "Relit les leçons, signale les erreurs et propose des améliorations.",
    none: "Aucune : pas de relecture",
  },
  {
    name: "coach",
    icon: "🎓",
    label: "révision",
    help: "Mène la révision d'un cours : plan, exercices, fiche, mini cours.",
    none: "Comme l'IA principale",
  },
  {
    name: "assistant",
    icon: "💬",
    label: "assistant",
    help: "La discussion en bas à droite, globale ou propre à un cours.",
    none: "Comme l'IA principale",
  },
];

type Shown = Pick<
  AppSettings,
  "fallbacks" | "fallback_enabled" | "fallback_up" | "roles" | "uses" | "connections"
>;

const same = (a: { connection_id: number; model: string }, b: { connection_id: number; model: string }) =>
  a.connection_id === b.connection_id && a.model === b.model;

/** Identifiant libre pour une nouvelle ligne. */
function freshId(lines: AILine[], line: { connection_id: number; model: string }): string {
  let id = `${line.connection_id}:${line.model}`;
  while (lines.some((l) => l.id === id)) id += "+";
  return id;
}

/**
 * Liste enregistrée, avec les rôles de chaque IA. Un rôle sans modèle prend celui de la
 * connexion. `before` : liste affichée, dont les lignes gardent leur identifiant.
 */
export function listDraft(settings: Shown, before: AILine[] = []): AIListDraft {
  const lines: AILine[] = [];
  for (const { connection_id, model } of settings.fallbacks) {
    const base = settings.connections.find((c) => c.id === connection_id)?.model;
    const roles = AI_HOLDERS.map((h) => h.name).filter((name) => {
      const choice = name === "coach" || name === "assistant" ? settings.uses[name] : settings.roles[name];
      return choice?.connection_id === connection_id && (choice.model || base) === model;
    });
    const line = { connection_id, model, roles };
    const known = before.find((l) => same(l, line) && !lines.some((taken) => taken.id === l.id));
    lines.push({ id: known?.id ?? freshId([...before, ...lines], line), ...line });
  }
  return { lines, enabled: settings.fallback_enabled, allowUp: settings.fallback_up };
}

export function listInput(draft: AIListDraft): FallbacksInput {
  return {
    entries: draft.lines.map(({ connection_id, model, roles }) => ({ connection_id, model, roles })),
    enabled: draft.enabled,
    allow_up: draft.allowUp,
  };
}

/** Déplace la ligne `from` à la place `to`, sans sortir de la liste. */
export function moveLine<T>(lines: T[], from: number, to: number): T[] {
  if (from === to || !(from in lines) || !(to in lines)) return lines;
  const out = [...lines];
  out.splice(to, 0, ...out.splice(from, 1));
  return out;
}

/** Ajoute une IA en bas de la liste ; une IA déjà présente n'est pas ajoutée deux fois. */
export function addLine(lines: AILine[], entry: { connection_id: number; model: string }): AILine[] {
  const line = { connection_id: entry.connection_id, model: entry.model.trim() };
  if (!line.model || lines.some((l) => same(l, line))) return lines;
  return [...lines, { id: freshId(lines, line), ...line, roles: [] }];
}

/**
 * Change le modèle d'une ligne : ses rôles la suivent. Si ce modèle avait déjà sa ligne sur la
 * même connexion, les deux n'en font plus qu'une, à la place de la ligne changée.
 */
export function changeModel(lines: AILine[], id: string, model: string): AILine[] {
  const line = lines.find((l) => l.id === id);
  if (!line || !model || line.model === model) return lines;
  const twin = lines.find((l) => l.id !== id && same(l, { ...line, model }));
  const roles = [...line.roles, ...(twin?.roles ?? [])];
  return lines.filter((l) => l !== twin).map((l) => (l === line ? { ...line, model, roles } : l));
}

/** Donne un rôle à une IA (l'IA qui l'avait le perd), ou le lui retire si elle l'avait. */
export function toggleRole(lines: AILine[], id: string, role: AIHolder): AILine[] {
  return lines.map((l) => {
    const without = l.roles.filter((r) => r !== role);
    return l.id === id && !l.roles.includes(role)
      ? { ...l, roles: [...without, role] }
      : { ...l, roles: without };
  });
}
