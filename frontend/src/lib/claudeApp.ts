/**
 * Écrire ses cours depuis l'app Claude (CLA-*) : le cours se crée sur le site, puis l'élève ajoute
 * Cursus à son Claude (connecteur) et lui demande d'écrire. Cursus ne garde aucun accès à son
 * compte Claude : c'est Claude qui se connecte à Cursus, avec l'accord de l'élève.
 */
import type { ClaudeAccessRequest } from "./api";

/** Page de Claude où l'on ajoute un connecteur. */
export const CLAUDE_CONNECTORS_URL = "https://claude.ai/customize/connectors";
export const CLAUDE_NEW_CHAT_URL = "https://claude.ai/new";

/** Message prêt à coller dans Claude. Le numéro évite toute confusion entre deux cours proches. */
export function claudeMessage(
  course: { id: number; title: string; topic: string; status: string },
  ask?: string,
): string {
  const name = course.title || course.topic;
  const what =
    ask ??
    (course.status === "ready"
      ? "écris la suite. Demande-moi d'abord combien de leçons je veux."
      : "écris-le. Demande-moi d'abord ce que j'en attends et combien de leçons écrire maintenant.");
  return `Avec le connecteur Cursus, ouvre mon cours « ${name} » (n° ${course.id}) et ${what}`;
}

/** Message pour refaire une leçon ; l'élève complète la fin. */
export function rewriteMessage(lesson: { id: number; title: string; course_id: number }): string {
  return `Avec le connecteur Cursus, réécris la leçon « ${lesson.title} » (lecon_id ${lesson.id}) de mon cours n° ${lesson.course_id}. Ce que je veux changer : `;
}

/** Demande de l'app Claude lue dans l'adresse de /connexion-claude ; null : lien incomplet. */
export function accessRequest(params: { get(name: string): string | null }): ClaudeAccessRequest | null {
  const read = (name: string) => params.get(name) ?? "";
  const request: ClaudeAccessRequest = {
    response_type: read("response_type"),
    client_id: read("client_id"),
    redirect_uri: read("redirect_uri"),
    code_challenge: read("code_challenge"),
    code_challenge_method: read("code_challenge_method"),
  };
  if (Object.values(request).some((value) => !value)) return null;
  const state = params.get("state");
  const resource = params.get("resource");
  return { ...request, ...(state !== null && { state }), ...(resource !== null && { resource }) };
}

/** Où l'accès sera envoyé : l'app Claude, ou un programme sur l'ordinateur de l'élève. */
export function accessTarget(redirectUri: string): "claude" | "computer" | "unknown" {
  let url: URL;
  try {
    url = new URL(redirectUri);
  } catch {
    return "unknown";
  }
  if (url.protocol === "https:" && ["claude.ai", "claude.com"].includes(url.host)) return "claude";
  if (url.protocol === "http:" && ["localhost", "127.0.0.1"].includes(url.hostname)) return "computer";
  return "unknown";
}
