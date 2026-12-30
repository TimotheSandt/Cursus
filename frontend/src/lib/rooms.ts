/**
 * Salons de quiz entre amis (SAL-*) : types de l'API et petites règles d'affichage.
 */
import { type Difficulty, THEME_INFO, type TriviaQuestion } from "./culture";

export type RoomKind = "theme" | "mix" | "subject";

export type RoomSettings = {
  kind: RoomKind;
  theme: string | null;
  subject: string;
  difficulty: Exclude<Difficulty, "niveau">;
  /** Pour la prochaine partie ; `total` est celui de la partie en cours ou finie. */
  question_count: number;
  seconds: number;
  /** Secondes de correction avant la suite ; 0 : l'hôte passe à la main. */
  reveal_seconds: number;
  /** Participatif : les IA des joueurs d'accord écrivent à tour de rôle, pas celle de l'hôte. */
  shared_ai: boolean;
};

export type RoomPlayer = {
  user_id: number;
  username: string;
  is_host: boolean;
  is_me: boolean;
  present: boolean;
  /** Joue la partie en cours ; sinon attend la prochaine. */
  playing: boolean;
  /** A validé sa réponse : elle ne change plus. */
  answered: boolean;
  score: number;
  rank: number | null;
  /** Pendant la correction seulement. */
  last_points: number | null;
  last_choice: number | null;
  /** Bonnes réponses, à la fin de la partie. */
  correct: number | null;
  /** Salon participatif, hors partie : son IA participe, et lots de questions écrits. */
  ai: boolean;
  ai_turns: number;
};

export type Room = RoomSettings & {
  code: string;
  /** Joueur dont l'IA écrit (ou a écrit) les questions, en participatif. */
  writer: string | null;
  /** Mon accord pour ce salon ; null : mon IA ne participe pas. */
  my_ai: { limit_usd: number | null; spent_usd: number } | null;
  status: "lobby" | "writing" | "preparing" | "prepared" | "running" | "finished";
  error: string | null;
  is_host: boolean;
  host: string;
  players: RoomPlayer[];
  number: number;
  total: number;
  phase: "ready" | "question" | "reveal" | null;
  phase_ms: number | null;
  remaining_ms: number | null;
  question: TriviaQuestion | null;
  /** Ma partie terminée, à relire. */
  quiz_id: number | null;
  xp: number | null;
};

export type RoomSummary = {
  code: string;
  title: string;
  host: string;
  players: number;
  status: Room["status"];
  /** Quelqu'un y est, ou y était il y a moins de 10 minutes. */
  active: boolean;
};

export type RoomsOverview = {
  rooms: RoomSummary[];
  invites: { code: string; title: string; sender: string; players: number }[];
  recent_players: string[];
};

/** Mêmes bornes que le serveur. */
export const MIN_QUESTIONS = 3;
export const MAX_QUESTIONS = 30;
export const COUNT_CHOICES = [5, 10, 15, 20, 30];

/** Nombre de questions tapé, ou null s'il n'est pas permis. */
export function parseCount(text: string): number | null {
  const n = Number(text);
  return Number.isInteger(n) && n >= MIN_QUESTIONS && n <= MAX_QUESTIONS ? n : null;
}

export const SECONDS_CHOICES: { value: number; label: string }[] = [
  { value: 10, label: "10 s · éclair" },
  { value: 20, label: "20 s · normal" },
  { value: 30, label: "30 s · tranquille" },
];

export const DEFAULT_SETTINGS: RoomSettings = {
  kind: "mix",
  theme: null,
  subject: "",
  difficulty: "croissante",
  question_count: 10,
  seconds: 20,
  reveal_seconds: 10,
  shared_ai: false,
};

export const REVEAL_CHOICES: { value: number; label: string }[] = [
  { value: 5, label: "5 s" },
  { value: 10, label: "10 s" },
  { value: 20, label: "20 s" },
  { value: 30, label: "30 s" },
  { value: 0, label: "👑 L'hôte passe à la suite" },
];

export const AI_LIMITS: { value: number | null; label: string }[] = [
  { value: null, label: "sans limite" },
  { value: 0.25, label: "0,25 $" },
  { value: 1, label: "1 $" },
  { value: 5, label: "5 $" },
];

export function formatSpent(usd: number): string {
  if (usd > 0 && usd < 0.01) return "moins de 0,01 $";
  return `${usd.toFixed(2).replace(".", ",")} $`;
}

/** Ce qui se passe pendant que les questions s'écrivent. */
export function writingText(room: Pick<Room, "status" | "shared_ai" | "writer" | "host">): string {
  const who = room.writer ? `L'IA de ${room.writer}` : "Une IA du salon";
  if (room.status === "writing")
    return `${who} écrit des questions et les vérifie : cela peut prendre quelques minutes. L'hôte pourra ensuite lancer la partie.`;
  const missing = room.shared_ai
    ? room.writer
      ? `${who} écrit celles qui manquent`
      : "S'il en manque de nouvelles pour vous tous, une IA du salon en écrit"
    : `S'il en manque de nouvelles pour vous tous, l'IA de ${room.host} en écrit`;
  return `${missing} et les vérifie : cela peut prendre quelques minutes. Ensuite, ${room.host} commence la partie.`;
}

export function roomTitle(room: Pick<RoomSettings, "kind" | "theme" | "subject">): string {
  if (room.kind === "subject") return room.subject;
  if (room.kind === "theme" && room.theme) return THEME_INFO[room.theme]?.label ?? room.theme;
  return "Mélange";
}

export const STATUS_LABELS: Record<Room["status"], string> = {
  lobby: "en attente",
  writing: "questions en préparation",
  preparing: "questions en préparation",
  prepared: "questions prêtes",
  running: "partie en cours",
  finished: "partie finie",
};

/**
 * Salon où revenir depuis une autre page (bulle), ou null : une partie en cours d'abord, sinon le
 * plus récent. Rien sur les pages des salons, qui le montrent déjà.
 */
export function roomToRejoin(rooms: RoomSummary[], pathname: string): RoomSummary | null {
  if (pathname === "/salons" || pathname.startsWith("/salons/")) return null;
  const active = rooms.filter((r) => r.active);
  return active.find((r) => r.status === "running") ?? active[0] ?? null;
}

/** Joueurs du premier au dernier ; ceux qui attendent la prochaine partie à la fin. */
export function byRank(players: RoomPlayer[]): RoomPlayer[] {
  return [...players].sort((a, b) => (a.rank ?? Infinity) - (b.rank ?? Infinity) || 0);
}

export function medal(rank: number | null): string {
  if (rank === null) return "…";
  return ["🥇", "🥈", "🥉"][rank - 1] ?? `${rank}e`;
}

/** Titre de fin de partie : « Tu gagnes ! », « Égalité entre… », « Bob gagne ! ». */
export function winnerText(players: RoomPlayer[]): string {
  const first = players.filter((p) => p.rank === 1);
  if (first.length === 0 || first[0].score === 0) return "Personne n'a marqué cette fois.";
  if (first.length > 1)
    return `Égalité entre ${first.map((p) => (p.is_me ? "toi" : p.username)).join(" et ")} !`;
  return first[0].is_me ? "Tu gagnes la partie !" : `${first[0].username} gagne la partie !`;
}

/**
 * Attente avant de relire l'état du salon. À la fin d'une phase, tous les navigateurs relisent
 * au même moment : chacun découvre la question suivante en même temps.
 */
export function nextPoll(room: Room): number {
  if (room.status === "finished") return 3000;
  if (room.status !== "running") return 1500;
  // La question reste ouverte un court instant après zéro (réponses en route).
  const end = (room.remaining_ms ?? 1000) + (room.phase === "question" ? 750 : 50);
  return Math.min(1000, end);
}

/** Code tapé ou lien collé : « https://…/salons/AB3DEF », « ab3-def ». */
export function parseCode(text: string): string {
  const linked = /\/salons\/([A-Za-z0-9]+)/.exec(text);
  return (linked ? linked[1] : text).replace(/[\s-]/g, "").toUpperCase();
}
