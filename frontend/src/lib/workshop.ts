/** Atelier : textes de l'estimation et du journal, fonctions pures (testées). */

import type { WorkshopEstimate, WorkshopStep } from "./api";

/** « 2 à 6 min · jusqu'à 8 étapes · ≈ 44 000 jetons lus · ≈ 0,17 $ » */
export function estimateText(e: WorkshopEstimate): string {
  const tokens = Math.round(e.input_tokens + e.output_tokens).toLocaleString("fr-FR");
  const cost = e.included
    ? "inclus dans ton abonnement"
    : e.cost_usd === null
      ? "prix du modèle inconnu"
      : e.cost_usd === 0
        ? "gratuit (IA locale)"
        : `≈ ${e.cost_usd.toLocaleString("fr-FR", { maximumFractionDigits: 2, minimumFractionDigits: 2 })} $ au plus`;
  return `${e.minutes_min} à ${e.minutes_max} min · jusqu'à ${e.steps} étapes · ≈ ${tokens} jetons · ${cost}`;
}

const MODES: Record<string, string> = {
  contraste: "contraste renforcé",
  eclaircir: "éclaircie",
  assombrir: "assombrie",
  gris: "en gris",
  nettete: "plus nette",
  contours: "contours",
};

function zone(args: WorkshopStep["args"]): string {
  if (!args || typeof args.x !== "number") return "";
  const pct = (v: unknown) => `${Math.round(Number(v) * 100)} %`;
  return ` (à ${pct(args.x)} du bord gauche, ${pct(args.y)} du haut, ${pct(args.w)} × ${pct(args.h)})`;
}

/** Une étape du journal, en français. */
export function stepLabel(step: WorkshopStep): string {
  switch (step.action) {
    case "info":
      return "Lecture des métadonnées";
    case "zoom":
      return `Zoom sur une zone${zone(step.args)}`;
    case "enhance":
      return `Zone ${MODES[String(step.args?.mode)] ?? "traitée"}${zone(step.args)}`;
    case "finish":
      return "Corrigé réécrit";
  }
}
