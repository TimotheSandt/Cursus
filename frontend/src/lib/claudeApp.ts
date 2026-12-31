/**
 * Écrire ses cours depuis son app d'IA (CLA-*) : le cours se crée sur le site, puis l'élève ajoute
 * Cursus à son Claude, Codex, Gemini… (connecteur) et lui demande d'écrire. Cursus ne garde aucun
 * accès à son compte chez eux : c'est l'app qui se connecte à Cursus, avec l'accord de l'élève.
 */
import type { ClaudeAccessRequest } from "./api";

/** Page de Claude où l'on ajoute un connecteur. */
export const CLAUDE_CONNECTORS_URL = "https://claude.ai/customize/connectors";
export const CLAUDE_NEW_CHAT_URL = "https://claude.ai/new";

/** Apps dont on donne les étapes ; « autre » : n'importe quelle app qui gère les serveurs MCP. */
export const AI_APPS = [
  { id: "claude", name: "Claude" },
  { id: "codex", name: "Codex (ChatGPT)" },
  { id: "gemini", name: "Gemini" },
  { id: "mistral", name: "Mistral" },
  { id: "autre", name: "Autre app" },
] as const;
export type AIAppId = (typeof AI_APPS)[number]["id"];

/** Étapes à montrer d'abord à qui a déjà connecté cette app (nom donné par le serveur). */
export function appOf(client: string | undefined): AIAppId {
  if (!client || /claude/i.test(client)) return "claude";
  if (/codex|chatgpt/i.test(client)) return "codex";
  if (/gemini|antigravity/i.test(client)) return "gemini";
  if (/mistral/i.test(client)) return "mistral";
  return "autre";
}

/** Nom d'une app connectée dans une phrase : « App Claude » se dit « Claude ». */
export function shortName(client: string): string {
  return client === "App Claude" ? "Claude" : client;
}

/** Message prêt à coller dans l'app. Le numéro évite toute confusion entre deux cours proches. */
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

/** Demande de l'app lue dans l'adresse de /connexion-app ; null : lien incomplet. */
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
