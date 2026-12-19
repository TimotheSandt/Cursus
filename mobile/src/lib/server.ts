/** Adresse du serveur Cursus saisie à la connexion (fonctions pures, testées). */

/**
 * « cursus.exemple.fr » → « https://cursus.exemple.fr ». Retire la barre finale et un « /api »
 * final (l'app ajoute elle-même /api/… aux chemins). null si l'adresse n'est pas http(s).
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
  const path = url.pathname.replace(/\/+$/, "").replace(/\/api$/, "");
  return `${url.protocol}//${url.host}${path}`;
}

/** Adresse du site pour une leçon (blocs que l'app ne sait pas encore afficher). */
export function webLessonUrl(server: string, lessonId: number): string {
  return `${server}/lessons/${lessonId}`;
}
