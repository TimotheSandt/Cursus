/**
 * Culture générale (CUL-*) : types de l'API et petites règles d'affichage.
 * Voir docs/CULTURE.md.
 */
import type { Reward } from "./api";
import { formatUsd } from "./costs";

export type QuizKind = "theme" | "mix" | "subject" | "daily" | "review" | "room";

export type CultureTheme = {
  code: string;
  label: string;
  icon: string;
  level: number;
  level_label: string;
  answered: number;
  correct: number;
  available: number;
  unseen: number;
  /** Intérêt d'après les notes, de -100 à 100 (null : aucune note). */
  interest?: number | null;
};

export type CultureSubject = { subject: string; theme: string; questions: number; unseen: number };

/** Sujets mis en avant (CUL-16). */
export type Popular = { today: CultureSubject[]; month: CultureSubject[]; ideas: CultureSubject[] };

/** Ce qui attend l'élève sur un sujet : jouable tout de suite, ou questions à faire écrire. */
export function subjectNote(s: CultureSubject): string {
  if (s.unseen >= 10) return "Prêt à jouer";
  return s.questions > 0 && s.unseen < s.questions
    ? "Déjà joué · l'IA écrira la suite"
    : "L'IA écrira les questions";
}

/** Assez de questions jamais vues, ou une IA pour en écrire. */
export function playable(s: CultureSubject, hasAi: boolean): boolean {
  return hasAi || s.unseen >= 10;
}

export type QuizSummary = {
  id: number;
  kind: QuizKind;
  title: string;
  day: string;
  correct: number;
  answered: number;
  total: number;
  finished: boolean;
};

export type CultureOverview = {
  themes: CultureTheme[];
  daily: { day: string; quiz_id: number | null; finished: boolean; correct: number | null; players: number };
  reviews_due: number;
  reviews_open: number;
  subjects: CultureSubject[];
  popular: Popular;
  recent: QuizSummary[];
  answered: number;
  correct: number;
  has_ai: boolean;
  /** Partie en cours de préparation en arrière-plan. */
  preparing?: Preparation | null;
};

export type AnswerStats = { count: number; correct: number; rate: number | null };

export type TriviaQuestion = {
  id: number;
  theme: string;
  difficulty: number;
  kind: "vrai_faux" | "qcm";
  question: string;
  choices: string[];
  /** Indices des choix, dans l'ordre où les montrer (choisi par le serveur). */
  order: number[];
  /** Connus seulement une fois la question répondue. */
  choice: number | null;
  correct: boolean | null;
  correct_index: number | null;
  explanation: string | null;
  /** Passage de l'explication qui montre la réponse, à mettre en avant. */
  highlight?: string | null;
  topic: string | null;
  /** Cours proposés, du plus utile aux autres échelles (topic en premier). */
  topics?: string[];
  stats: AnswerStats | null;
  reported: boolean;
  rating?: Rating | null;
};

export type Rating = "interessant" | "moyen" | "pas_interessant";

export const RATINGS: { value: Rating; label: string; icon: string }[] = [
  { value: "interessant", label: "Intéressant", icon: "🤩" },
  { value: "moyen", label: "Moyen", icon: "😐" },
  { value: "pas_interessant", label: "Pas intéressant", icon: "🥱" },
];

/**
 * La bonne réponse en toutes lettres (« l'affirmation est fausse », « c'était « Mercure » ») :
 * l'explication seule peut laisser un doute (CUL-17). Null tant qu'elle n'est pas connue.
 */
export function rightAnswerText(
  q: Pick<TriviaQuestion, "kind" | "choices" | "correct_index">,
): string | null {
  if (q.correct_index === null) return null;
  if (q.kind === "vrai_faux") return `l'affirmation est ${q.correct_index === 0 ? "vraie" : "fausse"}`;
  return `c'était « ${q.choices[q.correct_index]} »`;
}

/** L'explication coupée autour du passage à mettre en avant (vide s'il n'y en a pas). */
export function explanationParts(
  explanation: string,
  highlight: string | null | undefined,
): { before: string; key: string; after: string } {
  const at = highlight ? explanation.indexOf(highlight) : -1;
  if (!highlight || at < 0) return { before: explanation, key: "", after: "" };
  return {
    before: explanation.slice(0, at),
    key: highlight,
    after: explanation.slice(at + highlight.length),
  };
}

/** Goût pour un thème, d'après l'intérêt moyen des questions notées. */
export function tasteLabel(interest: number | null | undefined): string | null {
  if (interest === null || interest === undefined) return null;
  if (interest >= 34) return "Tu aimes";
  if (interest <= -34) return "Peu pour toi";
  return null;
}

export type Ranking = { players: number; average: number; beaten: number | null };

export type QuizResult = {
  correct: number;
  total: number;
  level_before: number | null;
  level_after: number | null;
  ranking: Ranking | null;
  /** Seulement dans la réponse qui termine la partie. */
  reward: Reward | null;
};

export type Quiz = {
  id: number;
  kind: QuizKind;
  title: string;
  theme: string | null;
  subject: string;
  level: number | null;
  questions: TriviaQuestion[];
  result: QuizResult | null;
};

export type QuizRequest = { kind: QuizKind; theme?: string; subject?: string };

/** Partie qui se prépare en arrière-plan : l'IA écrit et vérifie des questions (CUL-14). */
export type Preparation = {
  preparation_id: string;
  status: "running" | "done" | "failed";
  kind: QuizKind;
  theme: string | null;
  subject: string;
  quiz_id: number | null;
  error: string | null;
};

export function isPreparation(out: Quiz | Preparation): out is Preparation {
  return "preparation_id" in out;
}

/** Repère du bouton qui a lancé la partie : « daily », « theme:arts », « subject »… */
export function requestKey(request: Pick<QuizRequest, "kind"> & { theme?: string | null }): string {
  return request.kind === "theme" ? `theme:${request.theme}` : request.kind;
}

/** Ce qui se prépare : « Quiz « Les volcans » en préparation… ». */
export function preparationText(p: Preparation): string {
  if (p.kind === "subject") return `Quiz « ${p.subject} » en préparation…`;
  if (p.kind === "theme" && p.theme)
    return `Quiz « ${THEME_INFO[p.theme]?.label ?? p.theme} » en préparation…`;
  if (p.kind === "daily") return "Défi du jour en préparation…";
  return "Partie en préparation…";
}

export type BankKind = "general" | "theme" | "subject";

export type BankRequest = { kind: BankKind; theme?: string; subject?: string; count: number };

/** Remplissage de la banque de questions, en arrière-plan (CUL-15). */
export type BankJob = {
  kind: BankKind;
  theme: string | null;
  subject: string;
  count: number;
  status: "running" | "done" | "stopped" | "failed";
  step: "search" | "write";
  reused: number;
  added: number;
  sources: string[];
  error: string | null;
};

export type BankOption = { count: number; cost_usd: number | null; included_usd: number | null };

export type Bank = {
  options: BankOption[];
  job: BankJob | null;
  /** L'IA du compte écrit un lot de temps en temps, toutes les `contribute_every` parties. */
  contribute: boolean;
  contribute_every: number;
};

/** Nombre libre de questions à ajouter (mêmes bornes que le serveur). */
export const BANK_MIN = 12;
export const BANK_MAX = 10_000;

/** Assez cher (ou de prix inconnu) pour demander confirmation avant de lancer. */
export function needsConfirmation(option: BankOption): boolean {
  if (option.cost_usd === null || option.included_usd === null) return option.count > 48;
  return option.cost_usd >= 1 || option.included_usd >= 5;
}

const questions = (n: number) => `${n} question${n > 1 ? "s" : ""}`;

/** Où vont les questions : « Banque générale », « Histoire », « Les volcans ». */
export function bankTarget(job: Pick<BankJob, "kind" | "theme" | "subject">): string {
  if (job.kind === "subject") return `« ${job.subject} »`;
  if (job.kind === "theme" && job.theme) return `« ${THEME_INFO[job.theme]?.label ?? job.theme} »`;
  return "tous les thèmes";
}

/** Coût estimé d'un remplissage. */
export function bankCost(option: BankOption): string {
  if (option.cost_usd === null || option.included_usd === null) return "prix du modèle inconnu";
  const parts = [];
  if (option.cost_usd > 0) parts.push(`environ ${formatUsd(option.cost_usd)}`);
  if (option.included_usd > 0) parts.push("compris dans ton abonnement");
  return parts.length ? parts.join(", le reste ") : "gratuit";
}

/** Avancement ou bilan : « 5 questions reprises, 12 questions nouvelles ». */
export function bankCounts(job: Pick<BankJob, "reused" | "added">): string {
  const parts = [];
  if (job.reused) parts.push(`${questions(job.reused)} reprise${job.reused > 1 ? "s" : ""}`);
  if (job.added) parts.push(`${questions(job.added)} nouvelle${job.added > 1 ? "s" : ""}`);
  return parts.join(", ") || "aucune question ajoutée";
}

export type AnswerOut = { question: TriviaQuestion; finished: boolean; result: QuizResult | null };

export const DIFFICULTY_LABELS: Record<number, string> = { 1: "Facile", 2: "Moyen", 3: "Difficile" };

/** Première question sans réponse (ou la longueur si tout est répondu). */
export function firstUnanswered(quiz: Quiz): number {
  const i = quiz.questions.findIndex((q) => q.choice === null);
  return i === -1 ? quiz.questions.length : i;
}

/** « 62 % des joueurs ont trouvé » ; rien d'autre que soi : « Tu es le premier à y répondre ». */
export function rateText(stats: AnswerStats | null): string {
  if (!stats || stats.count === 0 || stats.rate === null) return "Personne n'y a encore répondu.";
  if (stats.count === 1) return "Tu es le premier à y répondre.";
  return `${stats.rate} % des joueurs ont trouvé (${stats.count} réponses).`;
}

/** Message de fin de partie selon le score. */
export function scoreComment(correct: number, total: number): string {
  if (total === 0) return "";
  const ratio = correct / total;
  if (ratio === 1) return "Sans faute ! Une vraie encyclopédie.";
  if (ratio >= 0.8) return "Excellent, tu en sais des choses.";
  if (ratio >= 0.5) return "Bien joué : et tu as appris quelques faits au passage.";
  return "C'est en se trompant qu'on retient : les explications sont là pour ça.";
}

/** Changement de niveau d'un thème après une partie. */
export function levelChange(result: QuizResult): "up" | "down" | "same" | null {
  if (result.level_before === null || result.level_after === null) return null;
  if (result.level_after > result.level_before) return "up";
  if (result.level_after < result.level_before) return "down";
  return "same";
}

/** Comparaison du défi du jour. */
export function rankingText(ranking: Ranking): string {
  if (ranking.beaten === null) return "Tu es le premier à finir le défi aujourd'hui.";
  return `Mieux que ${ranking.beaten} % des ${ranking.players - 1} autre${ranking.players > 2 ? "s" : ""} joueur${ranking.players > 2 ? "s" : ""} · moyenne du jour ${ranking.average.toLocaleString("fr-FR")}/10`;
}

/** Sujets de cours proposés par une question (le premier d'abord ; ancien format : `topic` seul). */
export function courseTopics(q: Pick<TriviaQuestion, "topic" | "topics">): string[] {
  if (q.topics?.length) return q.topics;
  return q.topic ? [q.topic] : [];
}

/** Lien « En faire un cours » : la création de cours, sujet déjà rempli. */
export function courseLink(topic: string): string {
  return `/nouveau?sujet=${encodeURIComponent(topic)}`;
}

/** Part de bonnes réponses (0 à 100), null sans réponse. */
export function successRate(correct: number, answered: number): number | null {
  return answered ? Math.round((100 * correct) / answered) : null;
}

/** Thèmes (mêmes codes que backend/app/culture/themes.py). */
export const THEME_INFO: Record<string, { label: string; icon: string }> = {
  histoire: { label: "Histoire", icon: "🏛️" },
  geographie: { label: "Géographie", icon: "🌍" },
  sciences: { label: "Sciences", icon: "🔬" },
  nature: { label: "Nature et animaux", icon: "🦉" },
  arts: { label: "Arts et littérature", icon: "🎨" },
  ecrans: { label: "Cinéma et séries", icon: "🎬" },
  musique: { label: "Musique", icon: "🎵" },
  sport: { label: "Sport", icon: "⚽" },
  societe: { label: "Société et économie", icon: "💼" },
  langue: { label: "Langue française", icon: "📖" },
};

/** Partie à relancer après celle-ci (même thème, même sujet) ; null pour le défi du jour et un salon. */
export function replayRequest(quiz: Quiz): QuizRequest | null {
  if (quiz.kind === "daily" || quiz.kind === "room") return null;
  if (quiz.kind === "theme" && quiz.theme) return { kind: "theme", theme: quiz.theme };
  if (quiz.kind === "subject") return { kind: "subject", subject: quiz.subject };
  return { kind: quiz.kind };
}
