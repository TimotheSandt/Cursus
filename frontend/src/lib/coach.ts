import type { CoachPace, CoachPriority, CoachResult, CoachSession, CoachTurn } from "./api";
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

/** Libellés des priorités du plan de révision. */
export const PRIORITIES: Record<CoachPriority, { label: string; tag: string }> = {
  essentiel: { label: "Essentiel", tag: "tag tag-sun" },
  point_faible: { label: "Point faible", tag: "tag tag-rust" },
  a_consolider: { label: "À consolider", tag: "tag" },
  acquis: { label: "Acquis", tag: "tag tag-moss" },
};

/** Secondes de pénalité par erreur dans la course contre la montre. */
export const RACE_PENALTY = 5;

/** Temps final d'une course : temps passé plus une pénalité par erreur. */
export function raceTime(elapsed: number, wrong: number): number {
  return Math.round((elapsed + RACE_PENALTY * wrong) * 10) / 10;
}

/** « 42,5 s » ou « 1 min 05 s ». */
export function formatSeconds(seconds: number): string {
  if (seconds < 60) return `${seconds.toLocaleString("fr-FR", { maximumFractionDigits: 1 })} s`;
  const whole = Math.round(seconds);
  return `${Math.floor(whole / 60)} min ${String(whole % 60).padStart(2, "0")} s`;
}

/** Une course vaut mieux qu'une autre : plus de bonnes réponses, puis moins de temps. */
export function isBetter(
  run: { correct: number; total: number; seconds: number },
  best: { correct: number; total: number; seconds: number } | null,
): boolean {
  if (best === null) return true;
  // Part de bonnes réponses (les courses n'ont pas toutes le même nombre de questions), puis temps.
  const mine = run.correct / run.total;
  const theirs = best.correct / best.total;
  return mine > theirs || (mine === theirs && run.seconds < best.seconds);
}

/** Nom du fichier PDF proposé par l'impression : « Fiche de révision – <titre> ». */
export function sheetTitle(course: string, scope: string): string {
  return `Fiche de révision – ${scope === "Tout le cours" ? course : `${course} – ${scope}`}`;
}
