import type { CourseFormat, CourseIdea, LevelPart } from "./api";

/** Mots pour parler des parties d'un cours : niveaux d'un parcours, ou chapitres d'un cours. */
export type UnitWords = {
  /** « niveau » / « chapitre » */
  one: string;
  /** « niveaux » / « chapitres » */
  many: string;
  /** « Niveau » / « Chapitre » */
  One: string;
  /** « ce niveau » / « ce chapitre » */
  this: string;
};

const WORDS: Record<CourseFormat, UnitWords> = {
  parcours: { one: "niveau", many: "niveaux", One: "Niveau", this: "ce niveau" },
  cours: { one: "chapitre", many: "chapitres", One: "Chapitre", this: "ce chapitre" },
  revision: { one: "chapitre", many: "chapitres", One: "Chapitre", this: "ce chapitre" },
};

/** Cours en chapitres (cours classique ou révision d'examen), et non parcours en niveaux. */
export function isChapters(format: CourseFormat | undefined): boolean {
  return format === "cours" || format === "revision";
}

/** Parties d'un chapitre de révision : l'essentiel, puis les détails facultatifs. */
export const REVISION_SECTIONS = {
  essentiel: "L'essentiel",
  details: "Pour aller dans le détail (facultatif)",
} as const;

/** Mots du format (un ancien cours sans format est un parcours). */
export function unitWords(format: CourseFormat | undefined): UnitWords {
  return WORDS[format ?? "parcours"];
}

/** « 3 chapitres », « 1 niveau ». */
export function countUnits(format: CourseFormat | undefined, count: number): string {
  const w = unitWords(format);
  return `${count} ${count > 1 ? w.many : w.one}`;
}

export const FORMAT_LABELS: Record<CourseFormat, { title: string; help: string }> = {
  parcours: {
    title: "Parcours",
    help: "De débutant à expert, en niveaux séparés.",
  },
  cours: {
    title: "Cours",
    help: "Un seul niveau, en chapitres comme un vrai cours ; tu ajoutes des chapitres quand tu veux.",
  },
  revision: {
    title: "Révision d'examen",
    help:
      "Pour réviser un cours : le niveau suit celui du cours, l'essentiel de chaque chapitre d'abord " +
      "(tout le cours vite), puis les détails si tu veux. Tu peux lever l'ordre imposé.",
  },
};

/** Étiquette d'une idée de sujet (rien pour la liste de départ). */
export const IDEA_LABELS: Record<CourseIdea["kind"], string | null> = {
  depart: null,
  proche: "dans la lignée",
  a_cote: "un pas de côté",
  loin: "pour changer",
};

/** Mini-niveaux d'un cours en chapitres, et la partie facultative. */
export const PART_LABELS: Record<LevelPart, string> = {
  bases: "Bases",
  coeur: "Cœur du cours",
  approfondi: "Approfondi",
  plus_loin: "Pour aller plus loin",
};

/** Titre de partie à afficher avant ce chapitre (au premier de chaque partie), sinon undefined. */
export function partHeading(levels: { part?: LevelPart | null }[], index: number): string | undefined {
  const part = levels[index]?.part;
  if (!part || levels[index - 1]?.part === part) return undefined;
  return PART_LABELS[part];
}
