/** Fiche de révision en A4 : texte en morceaux, découpage en pages (sans le navigateur). */

export type InlinePart = { kind: "text" | "bold" | "math"; value: string };

/** Découpe une ligne de la fiche : `**gras**` et formules `$...$` (le reste est du texte). */
export function inlineParts(text: string): InlinePart[] {
  const parts: InlinePart[] = [];
  const pattern = /\$([^$]+)\$|\*\*([^*]+)\*\*/g;
  let last = 0;
  for (const m of text.matchAll(pattern)) {
    const at = m.index ?? 0;
    if (at > last) parts.push({ kind: "text", value: text.slice(last, at) });
    if (m[1] !== undefined) parts.push({ kind: "math", value: m[1] });
    else parts.push({ kind: "bold", value: m[2] });
    last = at + m[0].length;
  }
  if (last < text.length) parts.push({ kind: "text", value: text.slice(last) });
  return parts;
}

/** A4 à 96 points par pouce : 210 × 297 mm. */
export const PAGE_WIDTH = 794;
export const PAGE_HEIGHT = 1123;
/** Marges haute et basse d'une page (le pied de page est dans la marge du bas). */
export const PAGE_MARGIN = 44;

export type Unit = { top: number; bottom: number };

/**
 * Pages de la fiche : [début, fin) dans la hauteur de la fiche dessinée d'un seul tenant. Une
 * case (en-tête, partie, cases de fin) n'est jamais coupée, sauf si elle dépasse une page.
 */
export function paginate(units: Unit[], room = PAGE_HEIGHT - 2 * PAGE_MARGIN): [number, number][] {
  if (units.length === 0) return [];
  const pages: [number, number][] = [];
  let start = units[0].top;
  let end = start;
  for (const u of units) {
    if (u.bottom - start > room && u.top > start) {
      pages.push([start, end]);
      start = u.top;
    }
    end = u.bottom;
    while (end - start > room) {
      // Case plus haute qu'une page : coupée net.
      pages.push([start, start + room]);
      start += room;
    }
  }
  pages.push([start, end]);
  return pages;
}

/** Nom du fichier PDF : « Fiche de révision - <titre>.pdf », sans caractère interdit. */
export function pdfName(title: string): string {
  const safe = title
    .replace(/[\\/:*?"<>|]+/g, " ")
    .replace(/\s+/g, " ")
    .trim();
  return `${safe || "Fiche de révision"}.pdf`;
}
