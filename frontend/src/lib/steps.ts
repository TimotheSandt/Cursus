import type { NodeState } from "./path";
import type { LessonSummary, Role } from "./api";
import { canWrite } from "./coauthors";

const STEP_ICONS: Record<LessonSummary["kind"], string> = {
  lesson: "⚪",
  test: "📝",
  exam: "🎓",
  recap: "⚡",
};

/** Icône et état d'une étape du parcours (leçon, test de module, résumé express, examen du niveau). */
export function stepStatus(l: LessonSummary, role: Role = "owner"): { icon: string; note: string | null } {
  if (l.generating) return { icon: "⏳", note: "en cours d'écriture" };
  if (l.locked) return { icon: "🔒", note: l.lock_reason ?? "pas encore ouverte" };
  if (l.completed && l.updated)
    return { icon: "🆕", note: "mise à jour depuis ton passage, à refaire si tu veux" };
  if ((l.kind === "test" || l.kind === "exam") && l.completed) {
    const score = `${l.score_correct}/${l.score_total}`;
    return l.passed
      ? { icon: "✅", note: `réussi (${score})` }
      : { icon: "🔁", note: `à retenter (${score}, 70 % requis)` };
  }
  if (l.completed) return { icon: "✅", note: null };
  if (l.stopped && canWrite(role)) return { icon: "⏹", note: "écriture arrêtée, ouvre-la pour l'écrire" };
  if (l.generation_error && canWrite(role))
    return { icon: "⚠️", note: "échec de l'écriture, ouvre-la pour réessayer" };
  const icon = STEP_ICONS[l.kind];
  if (l.generated) return { icon, note: null };
  return { icon, note: canWrite(role) ? "pas encore écrite" : "pas encore écrite par l'auteur" };
}

/** Signe affiché dans le nœud d'une étape sur le chemin (M05). */
const STEP_GLYPHS: Record<LessonSummary["kind"], string> = {
  lesson: "",
  test: "T",
  exam: "E",
  recap: "⚡",
};

/**
 * État d'une étape sur le chemin : faite, en cours (la prochaine à faire), fermée (examen pas
 * encore ouvert ou étape pas encore écrite), ou ouverte.
 */
export function stepNodeState(l: LessonSummary, nextLessonId: number | null): NodeState {
  if (l.completed && (l.kind === "lesson" || l.passed)) return "done";
  if (l.id === nextLessonId) return "now";
  if (l.locked || (!l.generated && !l.generating)) return "lock";
  return "open";
}

/** Signe du nœud : ✓ si fait, ▶ si en cours, sinon le numéro de la leçon ou le type d'étape. */
export function stepGlyph(l: LessonSummary, state: NodeState, number: number): string {
  if (state === "done") return "✓";
  if (state === "now") return "▶";
  if (l.completed && l.passed === false) return "↻";
  return STEP_GLYPHS[l.kind] || String(number);
}

/** État d'une étape dans l'avancement du module affiché en haut d'une leçon (UI-19). */
export type ModuleStepState = "done" | "current" | "todo";

/**
 * Avancement du module en haut d'une leçon : état de chaque étape (la leçon ouverte est
 * « current », même déjà faite), sa place dans le module et le nombre d'étapes faites.
 */
export function moduleProgress(
  steps: LessonSummary[],
  currentId: number,
): { states: ModuleStepState[]; position: number; done: number } {
  const states = steps.map((s): ModuleStepState => {
    if (s.id === currentId) return "current";
    return stepNodeState(s, null) === "done" ? "done" : "todo";
  });
  const done = steps.filter((s) => stepNodeState(s, null) === "done").length;
  return { states, position: steps.findIndex((s) => s.id === currentId) + 1, done };
}

/**
 * Libellé du lien vers l'étape qui suit une leçon : dans le même module, au module suivant,
 * ou au niveau suivant (après un résumé express ou l'examen du niveau). null s'il n'y a pas d'étape suivante.
 */
export function nextStepLabel(lesson: {
  kind: LessonSummary["kind"];
  next_lesson_id: number | null;
  module_steps: LessonSummary[];
}): string | null {
  if (lesson.next_lesson_id === null) return null;
  if (lesson.kind === "recap" || lesson.kind === "exam") return "Niveau suivant";
  return lesson.module_steps.some((s) => s.id === lesson.next_lesson_id)
    ? "Étape suivante"
    : "Module suivant";
}
