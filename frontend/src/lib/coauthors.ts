import type { Authors, CourseAuthor, CourseFormat, Role } from "./api";
import { formatUsd } from "./costs";
import { parseLimit } from "./shares";

/** Le créateur et ses co-auteurs font écrire et modifient le cours ; les autres le lisent. */
export function canWrite(role: Role): boolean {
  return role === "owner" || role === "author";
}

/** « ton IA » ou « l'IA de Léa ». */
export function aiOf(author: CourseAuthor, me: number): string {
  return author.id === me ? "ton IA" : `l'IA de ${author.username}`;
}

/** « par toi et lea », « par lea, toi et max » : les auteurs qui ont accepté (null si un seul). */
export function byline({ authors, me }: Pick<Authors, "authors" | "me">): string | null {
  const names = authors.filter((a) => a.accepted).map((a) => (a.id === me ? "toi" : a.username));
  if (names.length < 2) return null;
  return `par ${names.slice(0, -1).join(", ")} et ${names[names.length - 1]}`;
}

/** Limite facultative : vide = pas de limite (`null`) ; `undefined` si la saisie n'est pas valable. */
export function parseOptionalLimit(text: string): number | null | undefined {
  if (!text.trim()) return null;
  return parseLimit(text) ?? undefined;
}

/** Part de chacun : « 3 leçons · 0,41 $ sur 3,00 $ ». Un cours se compte en tours (ses séances). */
export function authorLine(author: CourseAuthor, turns: number[], format: CourseFormat): string {
  if (!author.accepted) return "invitation envoyée";
  const count = format === "cours" ? turns.filter((id) => id === author.id).length : author.lessons;
  const word = format === "cours" ? "tour" : "leçon";
  const written = `${count} ${word}${count > 1 ? "s" : ""}`;
  if (!author.lends) return `${written} · ne prête pas son IA`;
  // Espace insécable : « $ » ne passe pas seul à la ligne.
  const usd = (amount: number) => formatUsd(amount).replace(/ /g, "\u00a0");
  const spent = usd(author.spent_usd);
  return `${written} · ${author.limit_usd === null ? `${spent} dépensés` : `${spent} sur ${usd(author.limit_usd)}`}`;
}

/** Étiquette à droite d'un auteur : la limite d'abord, puis le tour. */
export function authorTag(author: CourseAuthor, data: Authors): { label: string; warn: boolean } | null {
  if (author.limit_reached) return { label: "limite atteinte", warn: true };
  if (author.id !== data.next_author_id) return null;
  return { label: author.id === data.me ? "ton tour" : "son tour", warn: false };
}

/** Qui écrira ce que le compte connecté lance maintenant. */
export function nextLine(data: Authors, format: CourseFormat): string {
  const what = format === "cours" ? "La prochaine séance que tu lances" : "La prochaine leçon que tu ouvres";
  const verb = format === "cours" ? "menée" : "écrite";
  const next = data.authors.find((a) => a.id === data.next_author_id);
  if (next) return `${what} sera ${verb} par ${aiOf(next, data.me)}.`;
  return "Aucune IA ne peut écrire en ce moment : relève une limite, ou prête une IA avec une clé API.";
}

/** Auteurs dont l'IA est prêtée mais ne sert que ce qu'ils lancent eux-mêmes (abonnement). */
export function selfOnly(data: Authors): CourseAuthor[] {
  return data.authors.filter((a) => a.id !== data.me && a.lends && !a.ready && !a.limit_reached);
}

/** « Écrire mes 3 prochaines leçons » : `count` est borné par ce qu'il reste à écrire. */
export function aheadLabel(count: number): string {
  if (count <= 0) return "Plus de leçon à écrire d'avance";
  return count === 1 ? "Écrire ma prochaine leçon" : `Écrire mes ${count} prochaines leçons`;
}
