import type {
  CoachImportance,
  CoachMastery,
  CoachPace,
  CoachPriority,
  CoachResult,
  CoachSession,
  CoachTurn,
} from "./api";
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

/** Poids d'un point du plan dans le cours ou l'examen. */
export const IMPORTANCES: Record<CoachImportance, { label: string; tag: string; rank: number }> = {
  essentiel: { label: "Essentiel", tag: "tag tag-sun", rank: 4 },
  important: { label: "Important", tag: "tag", rank: 3 },
  moyen: { label: "Moyen", tag: "tag opacity-85", rank: 2 },
  secondaire: { label: "Secondaire", tag: "tag opacity-65", rank: 1 },
};

/** Niveau actuel de l'élève sur un point du plan, mis à jour au fil de ses réponses :
 * `filled` cases pleines sur 5, de la couleur `color`. */
export const MASTERY: Record<CoachMastery, { label: string; color: string; filled: number }> = {
  maitrise: { label: "Maîtrisé", color: "bg-emerald-700", filled: 5 },
  acquis: { label: "Acquis", color: "bg-emerald-500", filled: 4 },
  en_cours: { label: "En cours", color: "bg-amber-400", filled: 3 },
  fragile: { label: "Fragile", color: "bg-orange-500", filled: 2 },
  rate: { label: "Raté", color: "bg-red-600", filled: 1 },
  a_voir: { label: "À voir", color: "", filled: 0 },
};

/** Niveaux du plus haut au plus bas. */
export const MASTERY_ORDER: CoachMastery[] = ["maitrise", "acquis", "en_cours", "fragile", "rate", "a_voir"];

/** Nom du fichier PDF proposé par l'impression : « Fiche de révision – <titre> ». */
export function sheetTitle(course: string, scope: string): string {
  return `Fiche de révision – ${scope === "Tout le cours" ? course : `${course} – ${scope}`}`;
}
