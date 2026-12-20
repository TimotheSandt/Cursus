/** Mécaniques d'apprentissage côté interface : fonctions pures, testées. */

import {
  DIFFICULTY_LABELS,
  LEVEL_LABELS,
  type AnswerResult,
  type Badge,
  type DayGoal,
  type XPFactor,
} from "./api";
import type { Block } from "./blocks";

/** Événement de fenêtre envoyé après un gain d'XP : la barre du haut se recharge. */
export const LEARNING_EVENT = "cursus:learning";

export function notifyLearning(): void {
  if (typeof window !== "undefined") window.dispatchEvent(new Event(LEARNING_EVENT));
}

/** Énoncé d'un exercice, en une ligne (titre d'une erreur du carnet). */
export function exercisePrompt(block: Block): string {
  switch (block.type) {
    case "quiz":
      return block.question;
    case "numeric":
    case "fill_blank":
    case "ordering":
    case "open_answer":
      return block.prompt;
    case "sandbox":
      return block.instructions || block.title;
    default:
      return "";
  }
}

/** Bonne réponse d'un exercice, en texte ; null si elle ne se résume pas (mini-jeu). */
export function expectedAnswer(block: Block): string | null {
  switch (block.type) {
    case "quiz":
      return block.choices[block.correct_index] ?? null;
    case "numeric":
      return block.unit ? `${block.answer} ${block.unit}` : String(block.answer);
    case "fill_blank":
      return block.answers[0] ?? null;
    case "ordering":
      return block.items.join(" → ");
    case "open_answer":
      return block.expected.join(" ; ");
    default:
      return null;
  }
}

/** Réponses notées par le lecteur de leçon (index du bloc → juste, réponse) pour l'API. */
export function answerResults(answers: Record<number, { correct: boolean; given: string }>): AnswerResult[] {
  return Object.entries(answers)
    .map(([index, a]) => ({ index: Number(index), correct: a.correct, given: a.given.slice(0, 500) }))
    .sort((a, b) => a.index - b.index);
}

/** Part de l'objectif du jour atteinte, de 0 à 100. */
export function goalPercent(today: DayGoal): number {
  if (today.goal <= 0) return 100;
  return Math.min(100, Math.round((today.xp / today.goal) * 100));
}

function dayNumber(iso: string): number {
  const [y, m, d] = iso.split("-").map(Number);
  return Date.UTC(y, m - 1, d) / 86_400_000;
}

/** « aujourd'hui », « demain », « dans 3 jours » : quand une erreur revient. */
export function dueLabel(due: string, today: string): string {
  const days = dayNumber(due) - dayNumber(today);
  if (days <= 0) return "aujourd'hui";
  if (days === 1) return "demain";
  return `dans ${days} jours`;
}

/** Badges obtenus, du plus récent au plus ancien. */
export function earnedBadges(badges: Badge[]): Badge[] {
  return badges
    .filter((b) => b.earned_at !== null)
    .sort((a, b) => (b.earned_at ?? "").localeCompare(a.earned_at ?? ""));
}

/** Nombre avec espace des milliers (« 1 240 »), comme dans les maquettes. */
export function formatXp(xp: number): string {
  return new Intl.NumberFormat("fr-FR").format(xp).replace(/\u202f|\u00a0/g, " ");
}

/** « ×0,25 · Débutant, module moyen » ; null quand le barème est celui de base. */
export function factorLabel(factor: XPFactor | null | undefined): string | null {
  if (!factor || factor.value === 1) return null;
  const value = new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 2 }).format(factor.value);
  const hardness = DIFFICULTY_LABELS[factor.difficulty].toLowerCase();
  return `×${value} · ${LEVEL_LABELS[factor.level]}, module ${hardness}`;
}
