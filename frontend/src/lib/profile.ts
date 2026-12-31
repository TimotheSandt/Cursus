import type { Lesson, MemoryNote, NoteKind, Suggestion, SuggestionStatus, Trust } from "./api";

export const NOTE_LABELS: Record<NoteKind, string> = {
  preference: "Comment j'aime apprendre",
  skill: "Ce que je sais",
  difficulty: "Ce qui me résiste",
  pedagogy: "Bonne pratique pédagogique",
  content: "Correction de contenu",
};

export const SOURCE_LABELS: Record<MemoryNote["source"], string> = {
  user: "écrit par toi",
  suggestion: "suggestion acceptée",
  assistant: "retenu par l'assistant",
};

export const STATUS_LABELS: Record<SuggestionStatus, string> = {
  pending: "⏳ relecture en cours",
  accepted: "✅ acceptée",
  partial: "🟡 acceptée en partie",
  rejected: "❌ non retenue",
  failed: "⚠️ relecture échouée",
};

/** Mise à jour de la leçon d'après une suggestion acceptée. */
export const APPLY_LABELS: Record<NonNullable<Suggestion["apply_status"]>, string> = {
  running: "✏️ L'IA met à jour la partie concernée…",
  applied: "✏️ Leçon mise à jour",
  unchanged: "👌 Rien à changer dans la leçon",
  failed: "⚠️ La mise à jour de la leçon a échoué",
};

/** Confiance lisible : « 80 % (4/5 acceptées) », ou « pas encore évaluée ». */
export function trustLabel(trust: Trust): string {
  if (trust.reviewed === 0) return "pas encore évaluée";
  const plural = trust.accepted > 1 ? "s" : "";
  return `${Math.round(trust.score * 100)} % (${trust.accepted}/${trust.reviewed} acceptée${plural})`;
}

/** Notes groupées par type, dans l'ordre d'affichage du profil. */
export function groupNotes(notes: MemoryNote[]): [NoteKind, MemoryNote[]][] {
  const order: NoteKind[] = ["preference", "skill", "difficulty", "content", "pedagogy"];
  return order
    .map((kind) => [kind, notes.filter((n) => n.kind === kind)] as [NoteKind, MemoryNote[]])
    .filter(([, items]) => items.length > 0);
}

/** Leçon à afficher : la version adaptée si le compte la veut et qu'elle est prête. */
export function displayedLesson(lesson: Lesson, adapted: boolean): Lesson {
  const ready = lesson.adaptation?.status === "ready" ? lesson.adaptation.blocks : null;
  return adapted && ready ? { ...lesson, blocks: ready } : lesson;
}
