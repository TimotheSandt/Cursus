/** Vraies images des leçons (Wikimedia Commons) : fonctions pures, testées. */

import type { ImageSpec } from "@shared/blocks";

/** Adresse acceptée : miniature de Wikimedia Commons seulement (comme le serveur et le site). */
export function commonsUrl(image: ImageSpec): string | null {
  return image.url && image.url.startsWith("https://upload.wikimedia.org/") ? image.url : null;
}

/** Proportions de l'image (largeur / hauteur), 4/3 si le serveur ne les donne pas. */
export function aspectRatio(image: ImageSpec): number {
  return image.width && image.height ? image.width / image.height : 4 / 3;
}

/** Crédit affiché sous l'image : « Auteur · Licence ». */
export function credit(image: ImageSpec): string {
  return `${image.author ?? "Auteur inconnu"} · ${image.license ?? "Licence libre"}`;
}
