import type { CoachPace, CoachResult, CoachSession, CoachTurn } from "./api";
import type { Block } from "./blocks";

/** Rythmes de la révision avec l'assistant (changeables pendant la séance). */
export const PACES: { value: CoachPace; label: string; hint: string }[] = [
  { value: "rapide", label: "Rapide", hint: "L'essentiel et une question éclair par point" },
  { value: "normal", label: "Normal", hint: "Rappel, exemple et un ou deux exercices" },
  { value: "approfondi", label: "Approfondi", hint: "Explications, pièges, exercices progressifs" },
];

const EXERCISES = new Set(["quiz", "ordering", "numeric", "fill_blank", "open_answer"]);

export function isExercise(block: Block): boolean {
  return EXERCISES.has(block.type) || (block.type === "sandbox" && block.is_exercise);
}

/** Indices des exercices notés d'un tour. */
export function exerciseIndexes(blocks: Block[]): number[] {
  return blocks.flatMap((b, i) => (isExercise(b) ? [i] : []));
}

/** Dernier tour de l'assistant, s'il attend la réponse de l'élève (rien après lui). */
export function waitingTurn(session: CoachSession): CoachTurn | null {
  const last = session.turns.at(-1);
  return last && last.role === "assistant" ? last : null;
}

/** Résultats donnés aux exercices du tour `index` (dans le tour de l'élève qui suit). */
export function resultsAfter(turns: CoachTurn[], index: number): CoachResult[] {
  const next = turns[index + 1];
  return next && next.role === "user" ? next.results : [];
}

/** Énoncé court d'un exercice, pour les tours passés. */
export function exercisePrompt(block: Block): string {
  switch (block.type) {
    case "quiz":
      return block.question;
    case "ordering":
    case "numeric":
    case "fill_blank":
    case "open_answer":
      return block.prompt;
    case "sandbox":
      return block.title;
    default:
      return "";
  }
}

export function scoreText(correct: number, answered: number): string {
  if (!answered) return "Aucun exercice fait";
  return `${correct}/${answered} juste${correct > 1 ? "s" : ""} (${Math.round((100 * correct) / answered)} %)`;
}

/** Texte de l'élève pour un tour : résultats seuls, message, ou les deux. */
export function userTurnText(turn: CoachTurn): string {
  const right = turn.results.filter((r) => r.correct).length;
  const results = turn.results.length ? `${right}/${turn.results.length} juste${right > 1 ? "s" : ""}` : "";
  return [results && `✔ ${results}`, turn.content].filter(Boolean).join(" · ") || "Continuer";
}
