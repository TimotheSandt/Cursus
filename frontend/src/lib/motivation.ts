/** Fin de leçon vivante et mécaniques qui donnent envie : fonctions pures, testées. */

import type { Quest } from "./api";

export type Performance = {
  /** Gros titre de la fin d'étape. */
  title: string;
  /** Étoiles gagnées, de 1 à 3. */
  stars: 1 | 2 | 3;
  /** Phrase sous le titre. */
  line: string;
};

/** Titre, étoiles et phrase de fin d'étape selon les exercices réussis du premier coup. */
export function performance(correct: number, total: number): Performance {
  if (total <= 0) return { title: "Étape terminée !", stars: 3, line: "Une marche de plus sur le chemin." };
  const ratio = correct / total;
  if (ratio >= 1)
    return { title: "Parfait !", stars: 3, line: "Tout juste du premier coup. Impressionnant." };
  if (ratio >= 0.7)
    return { title: "Bien joué !", stars: 2, line: `${correct} sur ${total} du premier coup.` };
  return {
    title: "C'est fait !",
    stars: 1,
    line: "Les exercices ratés reviendront dans ton carnet : c'est comme ça qu'on retient.",
  };
}

/**
 * Bonnes réponses d'affilée en fin de liste (ordre des blocs). Une erreur remet le compte à 0,
 * sans rien coûter d'autre.
 */
export function comboOf(answers: Record<number, { correct: boolean }>): number {
  const ordered = Object.entries(answers)
    .map(([i, a]) => [Number(i), a.correct] as const)
    .sort((a, b) => a[0] - b[0]);
  let combo = 0;
  for (let i = ordered.length - 1; i >= 0 && ordered[i][1]; i--) combo++;
  return combo;
}

/** Message de série d'exercices justes, ou null tant qu'il n'y en a pas deux. */
export function comboMessage(combo: number): string | null {
  if (combo < 2) return null;
  if (combo >= 5) return `${combo} d'affilée, inarrêtable !`;
  if (combo >= 3) return `${combo} d'affilée, ça chauffe !`;
  return "2 d'affilée !";
}

/** Valeur de départ d'une animation : ce qu'il y avait avant le gain (jamais négatif). */
export function before(after: number, gained: number): number {
  return Math.max(0, after - gained);
}

/** Avancement d'une barre, de 0 à 100. */
export function percentOf(value: number, max: number): number {
  if (max <= 0) return 100;
  return Math.max(0, Math.min(100, Math.round((value / max) * 100)));
}

/** « 2 / 3 quêtes » et si le coffre du jour est ouvert. */
export function questSummary(quests: Quest[]): { done: number; total: number; all: boolean } {
  const done = quests.filter((q) => q.done).length;
  return { done, total: quests.length, all: quests.length > 0 && done === quests.length };
}

/** Confettis : position, couleur, délai et rotation dérivés de l'indice (pas de hasard au rendu). */
export function confettiPieces(
  count: number,
): { left: number; delay: number; spin: number; hue: number; drift: number }[] {
  const colors = [24, 42, 95, 210, 340];
  return Array.from({ length: count }, (_, i) => ({
    left: (i * 37) % 100,
    delay: ((i * 53) % 40) / 100,
    spin: ((i * 71) % 360) - 180,
    hue: colors[i % colors.length],
    drift: ((i * 29) % 60) - 30,
  }));
}
