import type { ProviderModels, TokenPrice } from "./api";
import { formatUsd } from "./costs";

/** Modèles à proposer : la liste du fournisseur si elle a été lue (à jour), sinon les connus. */
export function modelChoices(known: string[], fromProvider: string[] | undefined): string[] {
  return [...new Set(fromProvider?.length ? fromProvider : known)];
}

const ACRONYMS = new Set(["gpt", "oss", "glm", "ai"]);

/**
 * Nom de modèle lisible, pour l'affichage seulement : « claude-opus-5-5 » → « Claude Opus 5.5 ».
 * Deux petits nombres qui se suivent sont une version ; une date garde son espace.
 */
export function modelLabel(model: string): string {
  const spaced = model
    .replace(/(^|-)(\d{1,2})-(\d{1,2})(?=-|$)/g, "$1$2.$3")
    .replace(/-+/g, " ")
    .trim();
  if (!spaced) return model;
  return spaced.replace(
    /(^|[ /])([a-z][a-z]*)/g,
    (_, before: string, word: string) =>
      before + (ACRONYMS.has(word) ? word.toUpperCase() : word[0].toUpperCase() + word.slice(1)),
  );
}

/** « Connexion · modèle » avec un modèle lisible ; le nom de la connexion ne change pas. */
export function readableAI(label: string): string {
  const at = label.lastIndexOf(" · ");
  if (at < 0) return label;
  return `${label.slice(0, at)} · ${modelLabel(label.slice(at + 3))}`;
}

// « opus 5.5 », « opus-5-5 » et « Opus 5 5 » se valent.
const plain = (text: string) =>
  text
    .toLowerCase()
    .replace(/[-.\s]+/g, " ")
    .trim();

/**
 * Modèles qui contiennent tous les mots tapés, avec ou sans tirets : d'abord le nom exact, puis
 * ceux qui contiennent le texte d'un seul tenant (« opus 5 6 » avant « opus 4 6 20260205 »).
 */
export function filterModels(choices: string[], text: string): string[] {
  const wanted = plain(text);
  const words = wanted.split(" ").filter(Boolean);
  const rank = (m: string) => (plain(m) === wanted ? 0 : plain(m).includes(wanted) ? 1 : 2);
  return choices.filter((m) => words.every((w) => plain(m).includes(w))).sort((a, b) => rank(a) - rank(b));
}

/** Modèle proposé qui porte ce nom (identifiant ou nom lisible), sinon null. */
export function findModel(choices: string[], text: string): string | null {
  const exact = text.trim();
  if (choices.includes(exact)) return exact;
  return choices.find((m) => plain(m) === plain(exact)) ?? null;
}

/** Identifiant à envoyer pour un texte tapé : un modèle proposé, sinon le texte sans espaces. */
export function modelId(choices: string[], text: string): string {
  return findModel(choices, text) ?? text.trim().replace(/\s+/g, "-");
}

/** Tous les modèles d'une connexion : les conseillés d'abord, puis le reste du fournisseur. */
export function orderedModels(known: string[], fetched: ProviderModels | undefined): string[] {
  const all = modelChoices(known, fetched?.models);
  return [...known.filter((m) => all.includes(m)), ...all.filter((m) => !known.includes(m))];
}

/** Prix pour un million de tokens : « 1,50 $ lus · 9,00 $ écrits ». */
export function priceText(price: TokenPrice | undefined): string {
  if (!price) return "prix inconnu";
  if (price.input_per_mtok === 0 && price.output_per_mtok === 0) return "gratuit";
  return `${formatUsd(price.input_per_mtok)} lus · ${formatUsd(price.output_per_mtok)} écrits`;
}
