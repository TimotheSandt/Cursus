import type { AIConnection, AIRoleName, AppSettings, Level, RolesInput } from "./api";

/** Choix d'un rôle dans le formulaire : connexion ("" : aucune) et modèle ("" : par défaut). */
export type RoleDraft = { connection: string; model: string };
export type RolesDraft = Record<AIRoleName, RoleDraft> & {
  lightMaxLevel: Level;
  reviewAuto: boolean;
};

export const ROLE_NAMES: AIRoleName[] = ["main", "light", "review"];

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
    lightMaxLevel: settings.light_max_level,
    reviewAuto: settings.review_auto,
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
    light_max_level: draft.lightMaxLevel,
    review_auto: draft.reviewAuto,
  };
}
