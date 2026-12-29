/** Amis et classements entre amis (AMI-*) : types de l'API et petites règles d'affichage. */
import { formatXp } from "./learning";

export type Board = "global" | "courses" | "culture" | "reviews" | "daily";
export type Period = "week" | "month" | "all";
export type Scope = "friends" | "site";

export type Person = { user_id: number; username: string };
export type Friend = Person & { level: number; title: string; streak: number };
export type Friends = {
  friends: Friend[];
  received: Person[];
  sent: Person[];
  /** Pseudos croisés en salon, pas encore amis. */
  suggestions: string[];
};

export type LeaderboardRow = Person & {
  is_me: boolean;
  /** XP, ou bonnes réponses pour le défi du jour. */
  value: number;
  /** null : rien gagné sur la période. */
  rank: number | null;
  level: number;
  streak: number;
};
export type Leaderboard = {
  board: Board;
  period: Period;
  scope: Scope;
  /** J'apparais dans le classement de tout le site. */
  joined: boolean;
  rows: LeaderboardRow[];
};

export const BOARDS: { value: Board; label: string; hint: string }[] = [
  {
    value: "global",
    label: "🏆 Global",
    hint: "Tous les XP : cours, culture G, révisions et quêtes du jour.",
  },
  { value: "courses", label: "🧭 Cours", hint: "Les XP des leçons, des tests et des examens." },
  { value: "culture", label: "🧠 Culture G", hint: "Les XP des parties de culture G et des salons." },
  {
    value: "reviews",
    label: "🔁 Révisions",
    hint: "Les XP des erreurs revues, des cartes et de l'assistant.",
  },
  {
    value: "daily",
    label: "📅 Défi du jour",
    hint: "Les bonnes réponses au défi de culture G d'aujourd'hui.",
  },
];

export const SCOPES: { value: Scope; label: string }[] = [
  { value: "friends", label: "👥 Mes amis" },
  { value: "site", label: "🌍 Tout le site" },
];

export const PERIODS: { value: Period; label: string }[] = [
  { value: "week", label: "Cette semaine" },
  { value: "month", label: "Ce mois-ci" },
  { value: "all", label: "Depuis toujours" },
];

export function valueLabel(board: Board, row: Pick<LeaderboardRow, "value" | "rank">): string {
  if (board === "daily") return row.rank === null ? "—" : `${row.value} / 10`;
  return `${formatXp(row.value)} XP`;
}

/** Phrase sous le classement : ma place, et l'écart avec celui de devant. */
export function standingText({ board, rows }: Pick<Leaderboard, "board" | "rows">): string {
  const me = rows.find((r) => r.is_me);
  if (!me) return "";
  if (me.rank === null)
    return board === "daily"
      ? "Tu n'as pas de score au défi d'aujourd'hui."
      : "Rien gagné pour l'instant sur cette période.";
  const ahead = rows.filter((r) => r.rank !== null && r.value > me.value).at(-1);
  if (!ahead) {
    const tied = rows.filter((r) => r.rank === 1).length > 1;
    return tied ? "Tu es premier ex æquo." : "Tu es en tête !";
  }
  const gap = ahead.value - me.value;
  const unit = board === "daily" ? `bonne${gap > 1 ? "s" : ""} réponse${gap > 1 ? "s" : ""}` : "XP";
  return `Encore ${formatXp(gap)} ${unit} pour rattraper ${ahead.username}.`;
}

/** Petit classement de l'accueil : les premiers, et moi même si je suis plus loin. */
export function topRows(rows: LeaderboardRow[], count = 3): LeaderboardRow[] {
  const top = rows.slice(0, count);
  const me = rows.find((r) => r.is_me);
  return me && !top.includes(me) ? [...top, me] : top;
}
