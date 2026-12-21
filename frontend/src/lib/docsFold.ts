/** Repli de la liste « Documents du cours » : le dernier choix de l'élève est gardé dans le
 * navigateur (tous cours confondus) ; sans choix, la liste est ouverte s'il y a peu de documents. */

export const DOCS_SHOWN = 3;
const KEY = "cursus.courseDocuments.open";

type Store = Pick<Storage, "getItem" | "setItem">;

function store(): Store | null {
  return typeof window === "undefined" ? null : window.localStorage;
}

/** Ouverte ou repliée à l'affichage : le choix gardé, sinon ouverte jusqu'à `DOCS_SHOWN` documents.
 * Un stockage bloqué (navigation privée…) compte comme « aucun choix ». */
export function docsOpenAtFirst(count: number, s: Store | null = store()): boolean {
  try {
    const v = s?.getItem(KEY) ?? null;
    if (v !== null) return v === "1";
  } catch {
    // stockage indisponible : on retombe sur la règle par défaut
  }
  return count <= DOCS_SHOWN;
}

/** Garde le choix de l'élève, seulement s'il change ce qui est affiché : le `toggle` que le
 * navigateur envoie quand `open` est posé au montage n'est pas un choix. */
export function rememberDocsOpen(now: boolean, shown: boolean, s: Store | null = store()): void {
  if (now === shown) return;
  try {
    s?.setItem(KEY, now ? "1" : "0");
  } catch {
    // stockage indisponible : le choix vaut pour cette page seulement
  }
}
