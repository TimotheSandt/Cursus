/** Affichage des fuseaux horaires (choix par ville dans Réglages, MEC-03). */
import type { TimezoneMatch } from "./api";

/** Objectifs du jour proposés en un clic ; on peut aussi taper n'importe quelle valeur. */
export const GOAL_PRESETS = [20, 50, 100, 200, 500, 1000];
export const MAX_DAILY_GOAL = 100_000;

/** Valeur tapée → objectif valide (entier de 1 à 100 000), ou null. */
export function parseGoal(text: string): number | null {
  const n = Number(text.trim());
  if (!Number.isInteger(n) || n < 1 || n > MAX_DAILY_GOAL) return null;
  return n;
}

/** Nom du pays en français (« CA » → « Canada »). */
export function countryName(code: string): string {
  try {
    return new Intl.DisplayNames(["fr"], { type: "region" }).of(code) ?? code;
  } catch {
    return code;
  }
}

/** Décalage actuel du fuseau (« UTC−5 »), ou chaîne vide si le fuseau est inconnu. */
export function utcOffset(timezone: string, at: Date = new Date()): string {
  try {
    const part = new Intl.DateTimeFormat("fr", { timeZone: timezone, timeZoneName: "shortOffset" })
      .formatToParts(at)
      .find((p) => p.type === "timeZoneName");
    return part?.value ?? "";
  } catch {
    return "";
  }
}

/** Heure qu'il est dans le fuseau (« 18:15 »). */
export function localTime(timezone: string, at: Date = new Date()): string {
  try {
    return new Intl.DateTimeFormat("fr", { timeZone: timezone, hour: "2-digit", minute: "2-digit" }).format(
      at,
    );
  } catch {
    return "";
  }
}

/** « Chicoutimi, Canada » */
export function cityLabel(match: TimezoneMatch): string {
  return `${match.city}, ${countryName(match.country)}`;
}

/** « heure de Montréal · UTC−5 » (ou « UTC−5 » si la ville est la référence de son fuseau). */
export function zoneHint(match: TimezoneMatch, at: Date = new Date()): string {
  const offset = utcOffset(match.timezone, at);
  return [match.reference ? `même heure que ${match.reference}` : "", offset].filter(Boolean).join(" · ");
}
