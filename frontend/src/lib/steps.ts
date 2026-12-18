import type { LessonSummary, Role } from "./api";

const STEP_ICONS: Record<LessonSummary["kind"], string> = {
  lesson: "⚪",
  test: "📝",
  exam: "🎓",
  recap: "⚡",
};

/** Icône et état d'une étape du parcours (leçon, test de module, résumé express, examen du niveau). */
export function stepStatus(l: LessonSummary, role: Role = "owner"): { icon: string; note: string | null } {
  if (l.generating) return { icon: "⏳", note: "en cours d'écriture" };
  if (l.kind === "exam" && l.locked)
    return { icon: "🔒", note: "ouvert une fois les leçons et tests du niveau terminés" };
  if (l.completed && l.updated)
    return { icon: "🆕", note: "mise à jour depuis ton passage, à refaire si tu veux" };
  if (l.kind !== "lesson" && l.completed) {
    const score = `${l.score_correct}/${l.score_total}`;
    return l.passed
      ? { icon: "✅", note: `réussi (${score})` }
      : { icon: "🔁", note: `à retenter (${score}, 70 % requis)` };
  }
  if (l.completed) return { icon: "✅", note: null };
  if (l.generation_error && role === "owner")
    return { icon: "⚠️", note: "échec de l'écriture, ouvre-la pour réessayer" };
  const icon = STEP_ICONS[l.kind];
  if (l.generated) return { icon, note: null };
  return { icon, note: role === "owner" ? "pas encore écrite" : "pas encore écrite par l'auteur" };
}
