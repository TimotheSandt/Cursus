import type { AIConnection, AIRoleName, AppSettings, CourseAIOptions, Level, RolesInput } from "./api";

/** Choix d'un rôle dans le formulaire : connexion ("" : aucune) et modèle ("" : par défaut). */
export type RoleDraft = { connection: string; model: string };
export type RolesDraft = Record<AIRoleName, RoleDraft> & {
  lightMinLevel: Level;
  lightMaxLevel: Level;
  lightAuto: boolean;
  reviewAuto: boolean;
  reviewIterations: number;
};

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
  return Object.keys(out).length ? out : null;
}
