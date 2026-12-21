import type { AIFallback, AIPick, AIRoleChoice, AppSettings, AssistantUse, UsesInput } from "./api";

/** Assistants qui ont leur IA par défaut, dans l'ordre affiché dans Réglages. */
export const ASSISTANT_USES: {
  use: AssistantUse;
  icon: string;
  label: string;
  hint: string;
  inherit: string;
}[] = [
  {
    use: "coach",
    icon: "🎓",
    label: "Révision avec l'assistant",
    hint: "Mène la révision d'un cours : faire le point, plan, exercices, fiche, course.",
    inherit: "l'IA principale",
  },
  {
    use: "coach_exam",
    icon: "📝",
    label: "Révision d'examen",
    hint: "La même chose, pour un cours « Révision d'examen ».",
    inherit: "celle de la révision",
  },
  {
    use: "assistant",
    icon: "💬",
    label: "Assistant",
    hint: "La discussion en bas à droite, globale ou propre à un cours.",
    inherit: "l'IA principale",
  },
];

/** Clé d'une IA de la liste (connexion + modèle), pour un <select>. */
export function pickKey(pick: { connection_id: number; model: string | null } | null | undefined): string {
  return pick && pick.model ? `${pick.connection_id}:${pick.model}` : "";
}

/** L'IA de la liste qui porte cette clé (null : aucune, ou elle n'y est plus). */
export function pickFromKey(fallbacks: AIFallback[], key: string): AIPick | null {
  const found = fallbacks.find((f) => pickKey(f) === key);
  return found ? { connection_id: found.connection_id, model: found.model } : null;
}

/**
 * Nom affiché d'une IA de la liste : le modèle, puis le fournisseur, puis le nom donné à la
 * connexion s'il dit autre chose (« gpt-5 · OpenAI (clé perso) »).
 */
export function aiLabel(fallback: AIFallback, settings: Pick<AppSettings, "connections">): string {
  const name = settings.connections.find((c) => c.id === fallback.connection_id)?.label.trim();
  const extra = name && name !== fallback.provider ? ` (${name})` : "";
  return `${fallback.model} · ${fallback.provider}${extra}`;
}

/** Choix enregistrés, sous forme de clés ("" : pas de choix, ou plus dans la liste). */
export function usesDraft(settings: Pick<AppSettings, "uses" | "fallbacks">): Record<AssistantUse, string> {
  const key = (choice: AIRoleChoice | undefined) => {
    const k = pickKey(choice);
    return settings.fallbacks.some((f) => pickKey(f) === k) ? k : "";
  };
  return {
    assistant: key(settings.uses.assistant),
    coach: key(settings.uses.coach),
    coach_exam: key(settings.uses.coach_exam),
  };
}

export function usesInput(fallbacks: AIFallback[], draft: Record<AssistantUse, string>): UsesInput {
  return {
    assistant: pickFromKey(fallbacks, draft.assistant),
    coach: pickFromKey(fallbacks, draft.coach),
    coach_exam: pickFromKey(fallbacks, draft.coach_exam),
  };
}

/**
 * IA utilisée par défaut par un assistant, d'après les réglages (sans choix dans la discussion) :
 * coach_exam → coach → IA principale ; assistant → IA principale.
 */
export function defaultAILabel(settings: AppSettings, use: AssistantUse): string {
  const chain: AssistantUse[] = use === "coach_exam" ? ["coach_exam", "coach"] : [use];
  for (const name of chain) {
    const key = pickKey(settings.uses[name]);
    const found = settings.fallbacks.find((f) => pickKey(f) === key);
    if (found) return aiLabel(found, settings);
  }
  return settings.active.main ? `IA principale (${settings.active.main})` : "IA principale";
}
