import type { LessonSummary } from "./api";

/** Icône et état d'une étape du parcours (leçon, test de module, examen final). */
export function stepStatus(l: LessonSummary): { icon: string; note: string | null } {
  if (l.generating) return { icon: "⏳", note: "en cours d'écriture" };
  if (l.kind === "exam" && l.locked) return { icon: "🔒", note: "ouvert une fois le reste terminé" };
  if (l.kind !== "lesson" && l.completed) {
    const score = `${l.score_correct}/${l.score_total}`;
    return l.passed
      ? { icon: "✅", note: `réussi (${score})` }
      : { icon: "🔁", note: `à retenter (${score}, 70 % requis)` };
  }
  if (l.completed) return { icon: "✅", note: null };
  if (l.generation_error) return { icon: "⚠️", note: "échec de l'écriture, ouvre-la pour réessayer" };
  const icon = l.kind === "test" ? "📝" : l.kind === "exam" ? "🎓" : "⚪";
  return { icon, note: l.generated ? null : "pas encore écrite" };
}
