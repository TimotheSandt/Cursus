/** Espace d'administration : types de l'API et textes. */

export type AdminAccount = {
  id: number;
  email: string;
  username: string | null;
  is_admin: boolean;
  sharing_blocked: boolean;
  suspended: boolean;
  quiz_editor: boolean;
  created_at: string;
  last_seen_at: string | null;
  courses: number;
  shared: number;
  followers: number;
  public: number;
};

export type AccountChange = Partial<Pick<AdminAccount, "sharing_blocked" | "suspended" | "quiz_editor">>;

export type AdminSharedCourse = {
  id: number;
  title: string;
  author: string;
  public: boolean;
  link: boolean;
  followers: number;
  removed_reason: string | null;
};

export type AdminReports = {
  courses: { course_id: number; title: string; author: string; reasons: string[] }[];
  questions: {
    question_id: number;
    question: string;
    answer: string;
    explanation: string;
    reasons: string[];
    reports: number;
    hidden: boolean;
  }[];
};

export type AdminSite = {
  registration_open: boolean;
  allow_weak_passwords: boolean;
  actions: { text: string; created_at: string }[];
};

export type AdminSubject = {
  key: string;
  name: string;
  theme: string;
  parent_key: string | null;
  /** Faux : pas encore rangé par l'IA. */
  sorted: boolean;
  personal: boolean;
  locked: boolean;
  questions: number;
  hidden: number;
  other_names: { key: string; name: string }[];
};

/** Rangement des sujets de Culture G (ADM-09). */
export type AdminSubjects = {
  themes: { code: string; label: string; icon: string; questions: number; hidden: number }[];
  subjects: AdminSubject[];
  moves: { id: number; text: string }[];
  review: AdminReview | null;
  has_ai: boolean;
  cost_usd: number | null;
  included_usd: number | null;
  /** Questions en service sans tags, et coût pour leur en donner. */
  untagged: number;
  tags_cost_usd: number | null;
  tags_included_usd: number | null;
  tagging: AdminTagging | null;
  /** Questions en service, celles jamais comparées aux autres, et coût au plus pour le faire. */
  in_service: number;
  uncompared: number;
  doubles_cost_usd: number | null;
  doubles_included_usd: number | null;
  doubles: AdminDoubles | null;
  /** Groupes à décider, et confiance à partir de laquelle l'IA agit d'office (null : jamais). */
  pairs_waiting: number;
  doubles_auto: number | null;
};

export type AdminPair = {
  id: number;
  confidence: number;
  identical: boolean;
  /** Celle que l'IA propose de retirer, et l'autre. */
  double_id: number;
  kept_id: number;
};

/** Questions qui se ressemblent (A, B et C), et les paires à décider entre elles. */
export type AdminPairGroup = { questions: AdminBankQuestion[]; pairs: AdminPair[] };

export type PairDecision = "accept" | "retire" | "link" | "apart";

/** Choix du réglage « sans me demander » : confiance demandée à l'IA. */
export const AUTO_LEVELS: { value: number | null; label: string }[] = [
  { value: 0, label: "Toujours" },
  { value: 50, label: "Confiance de 50 % ou plus" },
  { value: 70, label: "Confiance de 70 % ou plus" },
  { value: 80, label: "Confiance de 80 % ou plus" },
  { value: 90, label: "Confiance de 90 % ou plus" },
  { value: 95, label: "Confiance de 95 % ou plus" },
  { value: null, label: "Jamais : je décide de tout" },
];

/** Avancement des doubles sur toute la banque : « 397 questions sur 522 déjà comparées ». */
export function comparedText({ in_service, uncompared }: Pick<AdminSubjects, "in_service" | "uncompared">) {
  const done = Math.max(0, in_service - uncompared);
  const s = done > 1 ? "s" : "";
  return `${done} question${s} sur ${in_service} déjà comparée${s}`;
}

export type AdminDoubles = {
  status: "running" | "done" | "failed";
  step: "tags" | "compare";
  done: number;
  total: number;
  retired: number;
  linked: number;
  waiting: number;
  note: string | null;
  error: string | null;
};

export type AdminTagging = {
  status: "running" | "failed";
  done: number;
  total: number;
  /** Relance ou IA de secours en cours de route. */
  note: string | null;
  error: string | null;
};

export type AdminReview = {
  status: "running" | "done" | "failed";
  proposals: { number: number; kind: string; text: string }[];
  error: string | null;
};

export type AdminBankQuestion = {
  id: number;
  theme: string;
  subject: string;
  difficulty: number;
  question: string;
  choices: string[];
  correct_index: number;
  explanation: string;
  hidden: boolean;
  served: number;
  reports: number;
  ai: string;
  human: boolean;
  tags: string[];
  /** Retirée comme double : la question en service qui dit la même chose. */
  twin: string | null;
  /** Confiance de l'IA dans ce double (null : trouvé d'après les mots). */
  confidence: number | null;
};

/** `active` et `hidden` : au même endroit, avec la même recherche. */
export type AdminBankPage = {
  total: number;
  active: number;
  hidden: number;
  questions: AdminBankQuestion[];
};

/**
 * Sujets d'un thème dans l'ordre de l'arbre, avec leur profondeur. Avec une recherche : ceux
 * dont un nom la contient, et ce qui est au-dessus d'eux.
 */
export function subjectRows(
  subjects: AdminSubject[],
  theme: string,
  query: string,
): { subject: AdminSubject; depth: number }[] {
  const q = plain(query.trim());
  const visit = (parent: string | null, depth: number): { subject: AdminSubject; depth: number }[] =>
    subjects
      .filter((s) => s.theme === theme && s.parent_key === parent)
      .flatMap((s) => {
        const below = visit(s.key, depth + 1);
        const found = [s.name, ...s.other_names.map((o) => o.name)].some((n) => plain(n).includes(q));
        return found || below.length > 0 ? [{ subject: s, depth }, ...below] : [];
      });
  return visit(null, 0);
}

/** Nom d'un compte, à recopier pour le supprimer (comme le serveur : pseudo, sinon e-mail). */
export function accountName(a: Pick<AdminAccount, "username" | "email">): string {
  return a.username ?? a.email;
}

const plain = (text: string) => text.normalize("NFKD").replace(/\p{M}/gu, "").toLowerCase();

/** Comptes dont le pseudo ou l'e-mail contient la recherche (sans tenir compte des accents). */
export function filterAccounts(accounts: AdminAccount[], query: string): AdminAccount[] {
  const q = plain(query.trim());
  return accounts.filter((a) => plain(`${a.username ?? ""} ${a.email}`).includes(q));
}

/** « vu aujourd'hui », « vu il y a 3 jours »… en jours du calendrier local. */
export function seenText(lastSeen: string | null, now: Date): string {
  if (!lastSeen) return "pas vu récemment";
  const midnight = (d: Date) => Date.UTC(d.getFullYear(), d.getMonth(), d.getDate());
  const days = Math.max(0, Math.round((midnight(now) - midnight(new Date(lastSeen))) / 86_400_000));
  if (days === 0) return "vu aujourd'hui";
  if (days === 1) return "vu hier";
  if (days < 60) return `vu il y a ${days} jours`;
  return `vu il y a ${Math.floor(days / 30)} mois`;
}

/** Lien à envoyer ; le jeton après « # » n'est jamais écrit dans les journaux du serveur. */
export function passwordLink(token: string, origin: string): string {
  return `${origin}/mot-de-passe#${token}`;
}
