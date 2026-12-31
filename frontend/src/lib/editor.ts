/** Rédaction de la Culture G : défi du lendemain et questions écrites à la main (CUL-25, CUL-26). */

import { THEME_INFO } from "./culture";

export const DAILY_SIZE = 10;

export type EditorQuestion = {
  id: number;
  theme: string;
  subject: string;
  difficulty: number;
  kind: "vrai_faux" | "qcm";
  question: string;
  choices: string[];
  correct_index: number;
  explanation: string;
  topic: string;
  /** Écrite par un humain, seulement vérifiée par l'IA. */
  human: boolean;
  hidden: boolean;
  served: number;
  editable: boolean;
};

export type Draft = {
  /** Vide : pas encore choisi, ou celui que l'IA donnera à une catégorie nouvelle. */
  theme: string;
  difficulty: number;
  kind: "vrai_faux" | "qcm";
  question: string;
  choices: string[];
  correct_index: number;
  explanation: string;
  subject: string;
  topic: string;
  ai_helped: boolean;
};

export type EditorJob = {
  kind: "draw" | "write" | "complete" | "fix" | "save";
  status: "running" | "done" | "failed";
  questions: EditorQuestion[];
  /** Formulaire rempli ou corrigé par l'IA, ou à revoir après un refus. */
  draft: Draft | null;
  edits: number | null;
  error: string | null;
};

export type Editor = {
  day: string;
  opens_at: string;
  questions: EditorQuestion[];
  job: EditorJob | null;
  has_ai: boolean;
  cost_usd: number | null;
  included_usd: number | null;
};

export type SaveRequest = { draft: Draft; edits?: number; day?: string; replace?: number };

/** Où ranger une question : un thème général, ou un sujet précis (`theme` vide s'il est nouveau). */
export type Category = { theme: string; subject: string };

export type KnownCategory = Category & { questions: number };

const plain = (text: string) =>
  text
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase();

/** Thèmes généraux dont le nom contient tous les mots tapés. */
export function matchingThemes(typed: string): string[] {
  const words = plain(typed).split(/\s+/).filter(Boolean);
  return Object.entries(THEME_INFO)
    .filter(([, t]) => words.every((w) => plain(t.label).includes(w)))
    .map(([code]) => code);
}

/** Le nom tapé est exactement celui d'un thème : inutile d'en faire une catégorie. */
export function isTheme(typed: string): boolean {
  return Object.values(THEME_INFO).some((t) => plain(t.label) === plain(typed.trim()));
}

export function emptyDraft(): Draft {
  return {
    theme: "",
    difficulty: 2,
    kind: "qcm",
    question: "",
    choices: ["", "", "", ""],
    correct_index: 0,
    explanation: "",
    subject: "",
    topic: "",
    ai_helped: false,
  };
}

export function draftOf(q: EditorQuestion): Draft {
  const { theme, difficulty, kind, question, correct_index, explanation, subject, topic } = q;
  return {
    theme,
    difficulty,
    kind,
    question,
    choices: [...q.choices],
    correct_index,
    explanation,
    subject,
    topic,
    ai_helped: false,
  };
}

/** Change la forme en gardant ce qui a été tapé ; « Vrai » et « Faux » ne sont pas à écrire. */
export function withKind(draft: Draft, kind: Draft["kind"]): Draft {
  if (kind === draft.kind) return draft;
  const choices = kind === "vrai_faux" ? ["Vrai", "Faux"] : ["", "", "", ""];
  return { ...draft, kind, choices, correct_index: 0 };
}

/** Déplace la question `index` d'un cran (-1 : plus tôt, 1 : plus tard). */
export function moved(ids: number[], index: number, by: -1 | 1): number[] {
  const to = index + by;
  if (to < 0 || to >= ids.length) return ids;
  const out = [...ids];
  [out[index], out[to]] = [out[to], out[index]];
  return out;
}

/** « jeudi 31 décembre » */
export function dayText(day: string): string {
  return new Date(`${day}T12:00:00`).toLocaleDateString("fr-FR", {
    weekday: "long",
    day: "numeric",
    month: "long",
  });
}

/** Où en est le défi, et ce qui se passe si on s'arrête là. */
export function progressText(count: number): string {
  if (count === 0) return "Rien de préparé : les 10 questions seront tirées toutes seules dans la banque.";
  const left = DAILY_SIZE - count;
  if (left === 0) return "Les 10 questions sont choisies.";
  const chosen = `${count} question${count > 1 ? "s" : ""} choisie${count > 1 ? "s" : ""}`;
  return `${chosen}. ${left > 1 ? `Les ${left} autres seront tirées` : "La dernière sera tirée"} dans la banque.`;
}

/** Jusqu'à quand on peut le changer, à l'heure de celui qui regarde. */
export function deadlineText(opensAt: string, now: Date): string {
  const at = new Date(opensAt);
  if (at <= now) return "Des joueurs peuvent déjà l'ouvrir : dès que l'un d'eux commence, il ne change plus.";
  const time = at.toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" });
  const date = at.toLocaleDateString("fr-FR", { weekday: "long" });
  return `Tu peux le changer jusqu'à ce qu'un joueur le commence, au plus tôt ${date} à ${time} (ton heure).`;
}

/** Propositions à prendre pour les places libres : 3 faciles, 4 moyennes, 3 difficiles en tout. */
export function toFill(current: EditorQuestion[], proposed: EditorQuestion[]): number[] {
  const free = proposed.filter((p) => !p.hidden && !current.some((q) => q.id === p.id));
  const taken: EditorQuestion[] = [];
  const places = DAILY_SIZE - current.length;
  for (const [difficulty, wanted] of [
    [1, 3],
    [2, 4],
    [3, 3],
  ]) {
    const missing = wanted - current.filter((q) => q.difficulty === difficulty).length;
    taken.push(...free.filter((p) => p.difficulty === difficulty).slice(0, Math.max(0, missing)));
  }
  taken.push(...free.filter((p) => !taken.includes(p)));
  return taken.slice(0, places).map((p) => p.id);
}

export const JOB_TEXT: Record<EditorJob["kind"], string> = {
  draw: "Tirage et vérification des questions qui manquent…",
  write: "L'IA écrit et vérifie des questions…",
  complete: "L'IA remplit ce qui manque…",
  fix: "L'IA corrige les fautes…",
  save: "L'IA vérifie ta question…",
};
