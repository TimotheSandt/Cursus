import type {
  AIConnection,
  AIRoleName,
  AppSettings,
  CourseAIOptions,
  GenerationUnit,
  Level,
  ReviewScope,
  RolesInput,
} from "./api";

/** Choix d'un rôle dans le formulaire : connexion ("" : aucune) et modèle ("" : par défaut). */
export type RoleDraft = { connection: string; model: string };
export type RolesDraft = Record<AIRoleName, RoleDraft> & {
  lightMinLevel: Level;
  lightMaxLevel: Level;
  lightAuto: boolean;
  reviewAuto: boolean;
  reviewIterations: number;
  reviewScope: ReviewScope;
  generationUnit: GenerationUnit;
};

/** Ce que l'IA de revue lit d'un coup, dans l'ordre affiché (le niveau entier par défaut). */
export const REVIEW_SCOPES: { value: ReviewScope; label: string }[] = [
  { value: "niveau", label: "un niveau entier, quand tout le niveau est écrit" },
  { value: "cours", label: "le cours entier, quand tout le cours est écrit" },
  { value: "section", label: "une section entière, quand toute la section est écrite" },
  { value: "lecon", label: "chaque leçon, dès qu'elle est écrite" },
];

/** Ce qu'une demande d'écriture génère (la leçon seule par défaut). */
export const GENERATION_UNITS: { value: GenerationUnit; label: string }[] = [
  { value: "lecon", label: "la leçon ouverte" },
  { value: "section", label: "toute sa section" },
  { value: "niveau", label: "tout son niveau" },
];

export const ROLE_NAMES: AIRoleName[] = ["main", "light", "review"];
export const LEVEL_ORDER: Level[] = ["debutant", "intermediaire", "avance", "expert"];

/** Nom affiché d'une connexion : son nom, sinon le fournisseur (numéroté s'il y en a plusieurs). */
export function connectionName(conn: AIConnection, settings: Pick<AppSettings, "kinds" | "connections">) {
  if (conn.label) return conn.label;
  const kind = settings.kinds.find((k) => k.name === conn.kind)?.label ?? conn.kind;
  const same = settings.connections.filter((c) => c.kind === conn.kind);
  return same.length > 1 ? `${kind} n°${same.indexOf(conn) + 1}` : kind;
}

export function draftFrom(settings: AppSettings): RolesDraft {
  const role = (name: AIRoleName): RoleDraft => {
    const chosen = settings.roles[name];
    return { connection: chosen ? String(chosen.connection_id) : "", model: chosen?.model ?? "" };
  };
  return {
    main: role("main"),
    light: role("light"),
    review: role("review"),
    lightMinLevel: settings.light_min_level,
    lightMaxLevel: settings.light_max_level,
    lightAuto: settings.light_auto,
    reviewAuto: settings.review_auto,
    reviewIterations: settings.review_iterations,
    reviewScope: settings.review_scope,
    generationUnit: settings.generation_unit,
  };
}

export function rolesInput(draft: RolesDraft): RolesInput {
  const role = (name: AIRoleName) => {
    const { connection, model } = draft[name];
    return connection ? { connection_id: Number(connection), model: model.trim() || null } : null;
  };
  return {
    main: role("main"),
    light: role("light"),
    review: role("review"),
    light_min_level: draft.lightMinLevel,
    light_max_level: draft.lightMaxLevel,
    light_auto: draft.lightAuto,
    review_auto: draft.reviewAuto,
    review_iterations: draft.reviewIterations,
    review_scope: draft.reviewScope,
    generation_unit: draft.generationUnit,
  };
}

/** Niveau de fin ramené au niveau de début s'il le précède. */
export function orderedRange(start: Level, end: Level): [Level, Level] {
  return LEVEL_ORDER.indexOf(end) < LEVEL_ORDER.indexOf(start) ? [start, start] : [start, end];
}

/**
 * Paramètres avancés d'un cours dans le formulaire de création. "" : comme dans Réglages.
 * Pour l'IA économique et la revue, "off" : aucune pour ce cours.
 */
export type CourseAIDraft = Record<AIRoleName, RoleDraft> & {
  lightMinLevel: Level | "";
  lightMaxLevel: Level | "";
  lightAuto: "" | "oui" | "non";
  reviewAuto: "" | "oui" | "non";
  reviewIterations: string;
  reviewScope: ReviewScope | "";
  generationUnit: GenerationUnit | "";
};

export const EMPTY_COURSE_AI: CourseAIDraft = {
  main: { connection: "", model: "" },
  light: { connection: "", model: "" },
  review: { connection: "", model: "" },
  lightMinLevel: "",
  lightMaxLevel: "",
  lightAuto: "",
  reviewAuto: "",
  reviewIterations: "",
  reviewScope: "",
  generationUnit: "",
};

/** Options envoyées au serveur (seulement ce qui change), ou null si rien ne change. */
export function courseAIOptions(draft: CourseAIDraft): CourseAIOptions | null {
  const out: CourseAIOptions = {};
  for (const name of ROLE_NAMES) {
    const { connection, model } = draft[name];
    if (connection === "off") {
      if (name === "light") out.use_light = false;
      if (name === "review") out.use_review = false;
    } else if (connection) {
      out[name] = { connection_id: Number(connection), model: model.trim() || null };
    }
  }
  if (draft.lightMinLevel) out.light_min_level = draft.lightMinLevel;
  if (draft.lightMaxLevel) out.light_max_level = draft.lightMaxLevel;
  if (draft.lightAuto) out.light_auto = draft.lightAuto === "oui";
  if (draft.reviewAuto) out.review_auto = draft.reviewAuto === "oui";
  if (draft.reviewIterations.trim() !== "") out.review_iterations = Number(draft.reviewIterations);
  if (draft.reviewScope) out.review_scope = draft.reviewScope;
  if (draft.generationUnit) out.generation_unit = draft.generationUnit;
  return Object.keys(out).length ? out : null;
}

/** État d'un rôle tel qu'enregistré : prêt (avec l'IA utilisée), désactivé ou inutilisable. */
export type RoleStatus = { tone: "ok" | "off" | "error"; text: string };

export function roleStatus(settings: Pick<AppSettings, "active" | "errors">, name: AIRoleName): RoleStatus {
  const error = settings.errors[name];
  if (error) return { tone: "error", text: `Inutilisable : ${error}` };
  const active = settings.active[name];
  if (active) return { tone: "ok", text: active };
  return { tone: "off", text: name === "main" ? "Aucune IA prête" : "Désactivée" };
}

/** Rôles qui utilisent cette connexion (choix enregistrés). */
export function rolesUsing(settings: Pick<AppSettings, "roles">, connectionId: number): AIRoleName[] {
  return ROLE_NAMES.filter((name) => settings.roles[name]?.connection_id === connectionId);
}

/** Pictogramme d'un fournisseur, pour le repérer d'un coup d'œil. */
export function providerIcon(kind: string): string {
  if (kind.startsWith("claude") || kind === "anthropic") return "✳️";
  if (kind === "gemini") return "✨";
  if (kind === "openai") return "⚪";
  if (kind === "mistral") return "🌬️";
  if (kind === "openrouter") return "🔀";
  if (kind === "ollama") return "🦙";
  if (kind.startsWith("ovh")) return "☁️";
  return "🔌";
}

/**
 * Clé du formulaire des IA : il repart des réglages enregistrés seulement quand les choix
 * possibles changent (connexions, liste des IA de secours), jamais après son propre
 * enregistrement, pour ne pas couper la saisie.
 */
export function aiFormKey(settings: Pick<AppSettings, "connections" | "fallbacks">): string {
  const conns = settings.connections.map((c) => `${c.id}${c.complete ? "" : "?"}`).join(",");
  const list = settings.fallbacks.map((f) => `${f.connection_id}:${f.model}`).join(",");
  return `${conns}|${list}`;
}
