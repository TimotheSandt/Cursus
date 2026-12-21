import type { Offer } from "./api";

function plural(n: number, one: string, many: string): string {
  return `${n} ${n > 1 ? many : one}`;
}

/** Ce que fait « accepter » : une copie à soi, ou la mise à jour des documents de sa copie. */
export function offerSummary(offer: Offer): string {
  if (offer.copy_id === null) {
    const docs = offer.documents ? ` et ${plural(offer.documents, "document", "documents")}` : "";
    return (
      `${plural(offer.chapters, "chapitre", "chapitres")}${docs}. En acceptant, tu as ta propre copie : ` +
      "tu peux y ajouter tes documents et la réviser avec l'assistant."
    );
  }
  if (offer.added.length === 0 && offer.removed.length === 0 && offer.new_chapters.length === 0) {
    return "Rien n'a changé depuis le dernier partage.";
  }
  return (
    "Seuls ces documents et ces chapitres changent dans ta copie ; tes propres changements " +
    "(documents ajoutés ou retirés, révisions) sont gardés."
  );
}
