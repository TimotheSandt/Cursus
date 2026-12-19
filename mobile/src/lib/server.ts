/** Adresse du serveur Cursus saisie à la connexion (fonctions pures, testées). */

/** Réseau local (serveur de développement) : seul cas où http, sans chiffrement, est accepté. */
export function isLocalHost(hostname: string): boolean {
  const host = hostname.toLowerCase().replace(/^\[|\]$/g, "");
  if (host === "localhost" || host.endsWith(".local") || host === "::1") return true;
  const parts = host.split(".").map(Number);
  if (parts.length !== 4 || parts.some((n) => !Number.isInteger(n) || n < 0 || n > 255)) return false;
  const [a, b] = parts;
  return a === 127 || a === 10 || (a === 192 && b === 168) || (a === 172 && b >= 16 && b <= 31);
}

/**
 * « cursus.exemple.fr » → « https://cursus.exemple.fr ». Retire la barre finale et un « /api »
 * final (l'app ajoute elle-même /api/… aux chemins). null si l'adresse n'est pas https, ou http
 * hors du réseau local (le mot de passe et le jeton passeraient en clair).
 */
export function normalizeServer(input: string): string | null {
  let value = input.trim();
  if (!value) return null;
  if (!/^[a-z][a-z0-9+.-]*:\/\//i.test(value)) value = `https://${value}`;
  let url: URL;
  try {
    url = new URL(value);
  } catch {
    return null;
  }
  if (url.protocol !== "https:" && url.protocol !== "http:") return null;
  if (!url.hostname) return null;
  if (url.protocol === "http:" && !isLocalHost(url.hostname)) return null;
  const path = url.pathname.replace(/\/+$/, "").replace(/\/api$/, "");
  return `${url.protocol}//${url.host}${path}`;
}

/** Adresse du site pour une leçon (blocs que l'app ne sait pas encore afficher). */
export function webLessonUrl(server: string, lessonId: number): string {
  return `${server}/lessons/${lessonId}`;
}
