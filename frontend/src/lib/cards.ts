/** Cartes de mémorisation (maquette M10) côté interface : fonctions pures, testées. */

import type { CardDelay, CardGrade, Deck, Flashcard } from "./api";

export const GRADES: { grade: CardGrade; label: string; className: string; key: string }[] = [
  { grade: "again", label: "Je ne savais pas", className: "btn btn-rust", key: "1" },
  { grade: "hard", label: "Hésitant", className: "btn btn-ghost", key: "2" },
  { grade: "good", label: "Je savais", className: "btn btn-moss", key: "3" },
];

/** « dans 1 min », « demain », « dans 4 jours », « dans 2 mois ». */
export function delayLabel(delay: CardDelay): string {
  if (delay.minutes > 0) return `dans ${delay.minutes} min`;
  const days = delay.days;
  if (days <= 1) return "demain";
  if (days < 30) return `dans ${days} jours`;
  if (days < 365) return `dans ${Math.round(days / 30)} mois`;
  return "dans 1 an";
}

/** Jour local (AAAA-MM-JJ) lisible : « Demain », « Samedi », sinon « 24 déc. ». */
export function dayLabel(day: string, today: string): string {
  const [y, m, d] = day.split("-").map(Number);
  const [ty, tm, td] = today.split("-").map(Number);
  const date = new Date(Date.UTC(y, m - 1, d));
  const diff = Math.round((date.getTime() - Date.UTC(ty, tm - 1, td)) / 86_400_000);
  if (diff === 1) return "Demain";
  if (diff > 1 && diff < 7) {
    const name = date.toLocaleDateString("fr-FR", { weekday: "long", timeZone: "UTC" });
    return name.charAt(0).toUpperCase() + name.slice(1);
  }
  return date.toLocaleDateString("fr-FR", { day: "numeric", month: "short", timeZone: "UTC" });
}

/** Parts du paquet en pourcentages (maîtrisées, en apprentissage), pour la barre. */
export function deckShares(counts: Deck["counts"]): { known: number; learning: number } {
  const total = counts.new + counts.learning + counts.known;
  if (!total) return { known: 0, learning: 0 };
  return {
    known: Math.round((counts.known / total) * 100),
    learning: Math.round((counts.learning / total) * 100),
  };
}

/**
 * File de la séance après une réponse : la carte quitte la tête de file ; si elle revient
 * dans la séance (« Je ne savais pas »), elle repasse quelques cartes plus loin.
 */
export function nextQueue(queue: Flashcard[], answered: Flashcard, comesBackInSession: boolean): Flashcard[] {
  const rest = queue.filter((c) => c.id !== answered.id);
  if (!comesBackInSession) return rest;
  const at = Math.min(rest.length, 3);
  return [...rest.slice(0, at), answered, ...rest.slice(at)];
}

/** Bouton de séance : « Réviser 5 cartes » (à revoir + nouvelles), ou rien à faire. */
export function sessionLabel(deck: Pick<Deck, "due" | "new_in_session">): string | null {
  const total = deck.due + deck.new_in_session;
  if (!total) return null;
  const parts = [
    deck.due ? `${deck.due} à revoir` : null,
    deck.new_in_session ? `${deck.new_in_session} nouvelle${deck.new_in_session > 1 ? "s" : ""}` : null,
  ].filter(Boolean);
  return `Réviser ${total} carte${total > 1 ? "s" : ""} (${parts.join(" + ")})`;
}

export const STATUS_LABELS: Record<Flashcard["status"], string> = {
  new: "Nouvelle",
  learning: "En apprentissage",
  known: "Maîtrisée",
};
