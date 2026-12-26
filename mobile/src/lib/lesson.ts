/** Lecture d'une leçon dans l'app (fonctions pures, testées). */

import type { Block } from "@shared/blocks";
import { isExercise } from "@shared/blocks";

/** Blocs que l'app affiche elle-même ; les autres s'ouvrent sur le site (voir GAPS MOB). */
export const NATIVE_TYPES = new Set<Block["type"]>([
  "text",
  "math",
  "image",
  "quiz",
  "numeric",
  "fill_blank",
  "ordering",
]);

export function isNative(block: Block): boolean {
  return NATIVE_TYPES.has(block.type);
}

/** Exercices notés dans l'app : ceux qu'elle affiche. */
export function scoredIndexes(blocks: Block[]): number[] {
  return blocks.flatMap((b, i) => (isExercise(b) && isNative(b) ? [i] : []));
}

/**
 * Exercice que l'app ne sait pas encore faire (mini-jeu noté, question ouverte corrigée par l'IA). L'API exige une réponse par exercice : le score
 * d'une telle étape ne s'enregistre que sur le site.
 */
export function hasWebOnlyExercise(blocks: Block[]): boolean {
  return blocks.some((b) => isExercise(b) && !isNative(b));
}

/** Blocs qui demandent le site (graphiques, schémas, 3D, simulations, mini-jeux). */
export function webOnlyCount(blocks: Block[]): number {
  return blocks.filter((b) => !isNative(b)).length;
}

/** Part de bonnes réponses pour réussir un test, un résumé express ou un examen (comme l'API). */
export const PASS_RATIO = 0.7;

export function passed(correct: number, total: number): boolean {
  return total > 0 && correct / total >= PASS_RATIO;
}

/** Libellé court d'un bloc que l'app n'affiche pas. */
export const WEB_ONLY_LABELS: Partial<Record<Block["type"], string>> = {
  function_plot: "Graphique interactif",
  diagram: "Schéma",
  scene3d: "Scène 3D",
  simulation: "Simulation",
  sandbox: "Mini-jeu",
  open_answer: "Question ouverte",
};

/** Titre d'un bloc ouvert sur le site, quand il en a un. */
export function blockTitle(block: Block): string | null {
  switch (block.type) {
    case "function_plot":
    case "scene3d":
    case "simulation":
    case "sandbox":
      return block.title || null;
    case "diagram":
      return block.caption ?? null;
    default:
      return null;
  }
}
