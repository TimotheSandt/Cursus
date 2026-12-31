import type { Block, OpenAnswerBlock } from "./blocks";
import type {
  AdminAccount,
  AdminBankPage,
  AdminDoubles,
  AdminPairGroup,
  AdminReports,
  AdminReview,
  AdminSharedCourse,
  AdminSite,
  AdminSubjects,
  AdminTagging,
  PairDecision,
  AccountChange,
} from "./admin";
import type {
  AnswerOut,
  Bank,
  BankJob,
  BankOption,
  BankRequest,
  CultureOverview,
  CultureSubject,
  InterestingList,
  Preparation,
  Quiz,
  QuizRequest,
  Rating,
} from "./culture";
import type { Draft, Editor, EditorQuestion, KnownCategory, SaveRequest } from "./editor";
import type { Board, Friends, Leaderboard, Period, Scope } from "./friends";
import type {
  AdminLoginService,
  LinkedService,
  LoginService,
  PendingLink,
  ServiceKind,
} from "./loginServices";
import type { Room, RoomSettings, RoomsOverview } from "./rooms";

export type Health = { status: string; database: boolean };
export type Level = "debutant" | "intermediaire" | "avance" | "expert";

export const LEVEL_LABELS: Record<Level, string> = {
  debutant: "Débutant",
  intermediaire: "Intermédiaire",
  avance: "Avancé",
  expert: "Expert",
};

/** « Débutant », ou « Débutant → Avancé » pour une plage. */
export function levelRange(start: Level, end: Level): string {
  return start === end ? LEVEL_LABELS[start] : `${LEVEL_LABELS[start]} → ${LEVEL_LABELS[end]}`;
}

/** recap : résumé express d'un niveau (fiche + petit test) ; exam : examen du niveau. */
export type LessonKind = "lesson" | "test" | "exam" | "recap";
/** waiting : le plan attend l'app d'IA de l'auteur (voir lib/claudeApp.ts). */
export type CourseStatus = "planning" | "ready" | "failed" | "waiting";
/** owner : créateur ; author : co-auteur (COA-*), qui fait aussi écrire le cours ; reader : suit le cours ; visitor : cours public ouvert sans le suivre. */
export type Role = "owner" | "author" | "reader" | "visitor";
export type Visibility = "private" | "public";

/** state : cours partagé par copie, où en est le dernier partage avec ce compte. */
export type Reader = {
  id: number;
  email: string | null;
  via: "account" | "link" | "public";
  state: "pending" | "accepted" | "declined" | null;
};
/** by_copy : cours (en chapitres) partagé par copie, que le receveur doit accepter. */
export type Sharing = {
  link_token: string | null;
  visibility: Visibility;
  readers: Reader[];
  by_copy: boolean;
};

/** Auteur d'un cours à plusieurs (COA-*). `lessons` : leçons écrites par son IA. */
export type CourseAuthor = {
  id: number;
  username: string;
  is_creator: boolean;
  /** Faux : invitation pas encore acceptée. */
  accepted: boolean;
  lends: boolean;
  limit_usd: number | null;
  spent_usd: number;
  limit_reached: boolean;
  lessons: number;
  /** Son IA peut écrire ce que le compte connecté lance (un abonnement ne sert que son titulaire). */
  ready: boolean;
};
export type Authors = {
  authors: CourseAuthor[];
  me: number;
  /** Tours passés (ids des auteurs), les plus récents à la fin. */
  turns: number[];
  next_author_id: number | null;
  /** Leçons que le compte peut faire écrire d'avance. */
  ahead: number;
};
export type AuthorInvitation = {
  course_id: number;
  title: string;
  description: string;
  format: CourseFormat;
  levels: number;
  creator: string;
};

/** Fiche de révision en cases : texte avec **gras** et formules $...$ ; `formulas` en LaTeX. */
export type SheetSection = {
  title: string;
  importance: CoachImportance;
  points: string[];
  formulas: string[];
  example: string | null;
};
export type SheetDoc = {
  title: string;
  subtitle: string;
  corner_left: { items: string[] };
  corner_right: { items: string[] };
  sections: SheetSection[];
  by_heart: string[];
  self_check: string[];
};

/** Cours partagé avec le compte, en attente de son accord : sa propre copie (copy_id null) ou
 * la mise à jour de sa copie (documents added / removed, chapitres new_chapters). */
export type Offer = {
  id: number;
  via: "account" | "link";
  title: string;
  description: string;
  author_email: string | null;
  chapters: number;
  documents: number;
  copy_id: number | null;
  added: string[];
  removed: string[];
  /** Chapitres ajoutés par l'auteur que la copie n'a pas encore (« Grand › Petit »). */
  new_chapters: string[];
  created_at: string;
};

/** parcours : de débutant à expert en niveaux ; cours : un seul niveau (choisi par l'élève
 * ou par l'IA), en chapitres, pour travailler un cours ou réviser un examen : chacun avec
 * l'essentiel puis des détails facultatifs. */
export type CourseFormat = "parcours" | "cours";

export type CourseSummary = {
  id: number;
  role: Role;
  visibility: Visibility;
  title: string;
  topic: string;
  format: CourseFormat;
  level: Level;
  level_end: Level;
  /** Cours en chapitres dont l'IA a choisi le niveau. */
  level_auto?: boolean;
  description: string;
  /** Carte du savoir : domaine (voir DOMAIN_LABELS) et discipline ; null : pas classé. */
  domain: Domain | null;
  discipline: string | null;
  created_at: string;
  /** planning : l'IA prépare le plan ; failed : voir error. */
  status: CourseStatus;
  error: string | null;
  /** Cours écrit depuis l'app d'IA de l'auteur (Claude, Codex…), pas par les IA de Réglages. */
  claude_app?: boolean;
  full_generation: boolean;
  /** Cours appuyé sur de vrais papiers scientifiques. */
  use_papers: boolean;
  /** Résumé de la discussion de cadrage (ce que le cours doit couvrir), ou null. */
  brief: string | null;
  /** Génération complète en cours. */
  generating: boolean;
  lessons_total: number;
  lessons_generated: number;
  lessons_completed: number;
  /** Niveaux (étapes) du parcours, et combien sont validés (examen ou résumé express réussi). */
  levels_total: number;
  levels_validated: number;
  /** Étapes à suivre, et faites : sans les chemins pas commencés d'un parcours qui se sépare. */
  steps_total: number;
  steps_completed: number;
  /**
   * Parcours qui se sépare : ses routes complètes, chacune par les noms des chemins pris à chaque
   * séparation (vide : un seul tenant).
   */
  paths?: string[][];
  /** Chemin où tu en es (vide : aucun commencé). */
  chosen_path?: string[];
  /** Tout est validé jusqu'à une séparation : c'est le moment de choisir. */
  path_choice?: boolean;
  /** Prochaine étape à faire, en sautant les niveaux validés et les résumés express. */
  next_lesson_id: number | null;
  /** Cours en chapitres : ordre imposé levé par ce compte (toutes les étapes ouvertes). */
  unlocked?: boolean;
};

export type LessonSummary = {
  id: number;
  kind: LessonKind;
  title: string;
  summary: string;
  generated: boolean;
  generating: boolean;
  generation_error: string | null;
  /** Pas écrite parce qu'un auteur a arrêté la génération (pas une panne). */
  stopped?: boolean;
  completed: boolean;
  /**
   * Étape fermée tant qu'on n'y est pas arrivé : leçon d'après, section d'après, niveau d'après
   * (pas encore validé), examen (tout le niveau fait, ou au moins le résumé express vu).
   */
  locked: boolean;
  /** Pourquoi elle est fermée, en une phrase (null : ouverte). */
  lock_reason: string | null;
  score_correct: number | null;
  score_total: number | null;
  /** Tests, résumés express et examens : réussi (≥ 70 %), raté, ou null si pas encore fait. */
  passed: boolean | null;
  /** Mise à jour importante depuis que tu l'as faite (ton score est gardé) : tu peux la refaire. */
  updated: boolean;
  /** Notions de l'étape travaillées (leçon) ou vérifiées (test). */
  notions: string[];
};

/** planning : l'IA prépare le plan du niveau ; failed : voir error. */
/** todo : chapitre « pour aller plus loin » pas encore préparé (à la demande). */
export type LevelStatus = "planning" | "ready" | "failed" | "todo";
/** Mini-niveau d'un chapitre (cours en chapitres), ou partie « pour aller plus loin ». */
export type LevelPart = "bases" | "coeur" | "approfondi" | "plus_loin";
/** recap : le résumé express ; module : un module de leçons ; exam : l'examen du niveau. */
export type ModuleKind = "module" | "recap" | "exam";
/** Difficulté d'un module par rapport aux autres de son niveau : multiplie les XP. */
export type Difficulty = "facile" | "moyen" | "difficile";
export const DIFFICULTY_LABELS: Record<Difficulty, string> = {
  facile: "Facile",
  moyen: "Moyen",
  difficile: "Difficile",
};
export type CourseModule = {
  id: number;
  kind: ModuleKind;
  /** Branche du chemin ; null : tronc commun. */
  branch?: string | null;
  /** Examen : difficile ; cours d'avant : moyen. */
  difficulty?: Difficulty;
  /** Cours en chapitres : détails du chapitre (facultatifs, jamais bloquants). */
  detail?: boolean;
  title: string;
  level: Level | null;
  objectives: string[];
  lessons: LessonSummary[];
};
/** Un niveau (étape) du parcours : un cours complet, validé par son examen ou son résumé express. */
export type CourseLevel = {
  id: number;
  position: number;
  /** Niveau de base (plusieurs étapes peuvent partager le même). */
  level: Level;
  /** Cours en chapitres : mini-niveau ou « plus_loin » ; null pour un parcours. */
  part?: LevelPart | null;
  /** Chemin du niveau dans un parcours qui se sépare : noms pris à chaque séparation (vide : tronc). */
  path?: string[];
  title: string;
  description: string;
  /** Notions clés couvertes par ce niveau. */
  notions: string[];
  status: LevelStatus;
  /** null pour un non-auteur. */
  error: string | null;
  /** Génération de contenu en cours dans ce niveau. */
  generating: boolean;
  lessons_total: number;
  lessons_generated: number;
  lessons_completed: number;
  validated: boolean;
  /** essentiel : chapitre de révision dont l'essentiel est franchi. */
  validated_by: "exam" | "recap" | "essentiel" | null;
  recap_lesson_id: number | null;
  exam_lesson_id: number | null;
  next_lesson_id: number | null;
  /** Maîtrise de chaque notion du niveau, pour toi. */
  mastery: NotionState[];
  /**
   * Cours régénéré : tu avais déjà fait presque la même chose dans l'ancienne version ; le résumé
   * express puis l'examen suffisent (simple indication, rien n'est validé).
   */
  already_seen?: boolean;
  /** Branche que tu as commencée (null : aucune, ou niveau sans branche). */
  chosen_branch?: string | null;
  /** Dans l'ordre : le résumé express, les modules de leçons, l'examen. */
  modules: CourseModule[];
};

/** Connecteur Cursus des apps d'IA : son adresse, et les apps connectées à ce compte. */
export type ClaudeConnector = {
  url: string;
  connections: { client: string; created_at: string; last_used_at: string }[];
};
/** Où en est l'écriture d'un cours par l'app de l'élève. */
export type ClaudeWriting = ClaudeConnector & {
  running: boolean;
  /** App qui écrit (« Claude », « Codex »…) ; null si rien ne tourne. */
  app: string | null;
  /** « écriture de « Le courant » » ; null si rien ne tourne. */
  activity: string | null;
  /** Étapes écrites cette fois. */
  written: string[];
  /** Leçons demandées cette fois. */
  wanted: number;
};
/**
 * App qui demande l'accès : connue de Cursus, programme de l'ordinateur, ou autre site (`name` est
 * alors son adresse). `claims` : nom qu'elle se donne, sans garantie.
 */
export type AskingApp = { kind: "known" | "computer" | "site"; name: string; claims: string | null };
/** Demande d'accès d'une app (paramètres OAuth de /connexion-app). */
export type ClaudeAccessRequest = {
  response_type: string;
  client_id: string;
  redirect_uri: string;
  code_challenge: string;
  code_challenge_method: string;
  state?: string;
  resource?: string;
};

export type CourseInput = {
  /** Écrit depuis l'app d'IA de l'élève, avec son abonnement : rien n'est lancé à la création. */
  claudeApp?: boolean;
  topic: string;
  /**
   * « parcours » par défaut. Pas de niveau à choisir : un parcours va des bases à l'expert, et
   * l'IA choisit celui d'un cours en chapitres.
   */
  format?: CourseFormat;
  documentIds?: number[];
  generateAll?: boolean;
  usePapers?: boolean;
  /** Résumé de la discussion de cadrage, transmis au plan et aux leçons. */
  brief?: string;
  /** Paramètres avancés (IA, plage, relecture) ; null : réglages du compte. */
  aiOptions?: CourseAIOptions | null;
};

/** Idée de sujet : liste de départ, ou tirée des cours du compte (proche, un peu / très à côté). */
export type CourseIdea = {
  topic: string;
  kind: "depart" | "proche" | "a_cote" | "loin" | "domaine";
  reason: string;
};
/** Domaine (et discipline) de la carte du savoir dont on veut des idées. */
export type IdeasPlace = { domain: string; discipline?: string | null };
/** Idée de cours gardée pour plus tard (rien n'est généré avant « Créer le cours »). */
export type IdeaSource = "creation" | "culture" | "manuel";
export type SavedIdea = { id: number; topic: string; reason: string; source: IdeaSource };
export type SavedIdeaInput = { topic: string; reason?: string; source: IdeaSource };
export type CourseIdeas = {
  ideas: CourseIdea[];
  personalized: boolean;
  by: string | null;
  /** Pourquoi la liste de départ est montrée malgré des cours (pas d'IA, échec). */
  error: string | null;
  /** Domaine (et discipline) de la carte dont viennent les idées ; null : d'après les cours. */
  domain?: string | null;
  discipline?: string | null;
};

/** Discussion de cadrage avant la création (rien n'est enregistré côté serveur). */
export type FramingMessage = { role: "user" | "assistant"; content: string };
export type FramingTurn = {
  reply: string;
  choices: string[];
  ready: boolean;
  brief: string | null;
};

/** Papier scientifique réel (Semantic Scholar ou arXiv), jamais inventé par l'IA. */
export type Paper = {
  id: number | null;
  source: "semantic_scholar" | "arxiv";
  title: string;
  authors: string[];
  year: number | null;
  abstract: string;
  url: string;
  pdf_url: string | null;
  venue: string | null;
  citations: number | null;
  is_review: boolean;
};
/** Lecture d'une leçon : citée dans le texte, ou proposée « pour aller plus loin ». */
export type LessonPaper = Paper & { reason: string; cited: boolean };

export type DocumentRef = { id: number; filename: string };

/** Source d'un cours : papier, document importé ou page web, classée. */
export type SourceTier = "essentielle" | "pepite" | "autre";
export type CourseSource = {
  key: string;
  kind: "paper" | "document" | "web";
  title: string;
  url: string | null;
  paper: Paper | null;
  /** « essentielle », « pepite » (intéressante même si moins importante) ou « autre ». */
  tier: SourceTier;
  /** Pourquoi la lire, d'après le classement de l'IA. */
  note: string | null;
  /** Le cours entier s'appuie dessus. */
  base: boolean;
  cited_in: { id: number; title: string }[];
  suggested_in: { id: number; title: string }[];
  reasons: string[];
};
export type CourseSources = {
  sources: CourseSource[];
  /** IA qui a fait le classement ; null : classement par nombre de leçons qui s'en servent. */
  ranked_by: string | null;
  ranked_at: string | null;
};
export type Source = {
  document_id: number;
  filename: string;
  page: number | null;
  excerpt: string;
  /** Page web d'origine, quand le document vient d'une adresse. */
  url?: string | null;
};
export type DocumentInfo = {
  id: number;
  filename: string;
  kind: string;
  size: number;
  page_count: number | null;
  /** Page web d'origine (document importé depuis une adresse), sinon null. */
  source_url: string | null;
  chunk_count: number;
  characters: number;
  created_at: string;
  /** Nombre de cours qui s'appuient déjà sur ce document. */
  course_count: number;
};
/** Page web d'un cours, comparée à sa version importée. */
export type SourceCheck = {
  document_id: number;
  filename: string;
  url: string;
  state: "same" | "changed" | "very_different" | "unreachable";
};
/** Ce qu'on garde de l'ancien cours : des parties entières, seulement des idées, ou rien. */
export type KeepChoice = "parts" | "ideas" | "none";
export type RegenerateBody = {
  /** Attentes après la discussion ; vide : celles du cours ne changent pas. */
  brief: string;
  keep: KeepChoice;
  modernize: boolean;
  /** Nouvelle liste des documents du cours (absente : ne change pas). */
  document_ids?: number[];
  generate_all: boolean;
};
/** Révision menée par l'assistant (ASR-*). */
export type CoachPace = "rapide" | "normal" | "approfondi";
export type CoachResult = { index: number; correct: boolean; given: string };
export type CoachTurn = {
  id: number;
  role: "assistant" | "user";
  content: string;
  blocks: Block[];
  lesson_ids: number[];
  suggestions: string[];
  results: CoachResult[];
  created_at: string;
};
export type CoachSummary = {
  id: number;
  course_id: number;
  level_id: number | null;
  /** Petit chapitre (section) révisé dans ce chapitre ; null : tout le chapitre. */
  module_id: number | null;
  /** Titre du niveau / chapitre révisé (« Chapitre › petit chapitre »), ou « Tout le cours ». */
  scope: string;
  pace: CoachPace;
  /** « point » : le point de départ sur tout le cours, fait une fois ; « seance » : une révision. */
  kind: "point" | "seance";
  /** Faire le point (échange + petit test) ; « revision » : réviser en suivant le plan. */
  phase: "diagnostic" | "revision";
  goal: string;
  status: "active" | "done";
  covered: number;
  total: number;
  correct: number;
  answered: number;
  created_at: string;
  updated_at: string;
};
export type CoachPriority = "essentiel" | "point_faible" | "a_consolider" | "acquis";
export type CoachImportance = "essentiel" | "important" | "moyen" | "secondaire";
export type CoachMastery = "a_voir" | "rate" | "fragile" | "en_cours" | "acquis" | "maitrise";
export type CoachPlanItem = {
  lesson_id: number;
  title: string;
  priority: CoachPriority;
  /** Poids du point dans le cours ou l'examen. */
  importance: CoachImportance;
  /** Niveau actuel de l'élève sur ce point, mis à jour par l'assistant. */
  level: CoachMastery;
  /** Où est le point : « grand chapitre › petit chapitre ». */
  where: string;
  reason: string;
  covered: boolean;
};
/** Question du test du mini cours (corrigée dans le navigateur). */
export type MiniQuestion = Extract<Block, { type: "quiz" | "fill_blank" | "numeric" }>;
/**
 * Mini cours de révision : leçon très condensée de tout le périmètre, puis un test qui résume
 * tout (à relire quand on a déjà tout révisé).
 */
export type CoachMini = {
  title: string;
  blocks: Block[];
  test: MiniQuestion[];
  best: { correct: number; total: number } | null;
};
export type CoachSession = CoachSummary & {
  covered_ids: number[];
  /** Plan de révision de l'IA, dans l'ordre (vide pendant le diagnostic). */
  plan: CoachPlanItem[];
  /** Fiche de révision en Markdown, null tant qu'elle n'est pas écrite. */
  /** Ancienne fiche (Markdown), jusqu'à sa réécriture. */
  sheet: string | null;
  /** Fiche mise en page pour le PDF (cases des coins, parties, par cœur, questions). */
  sheet_doc: SheetDoc | null;
  /** Bilan du point de départ (sur tout le cours), repris par chaque séance ; null avant. */
  assessment: string | null;
  /** Niveau actuel sur la partie révisée, mis à jour par l'assistant au fil des réponses. */
  level_now: string | null;
  mini: CoachMini | null;
  /** IA choisie dans la discussion ; null : celle des réglages. */
  ai: AIRoleChoice | null;
  /** Cours à plusieurs auteurs : pseudo de celui dont l'IA mène la séance (null : la tienne). */
  ai_by?: string | null;
  turns: CoachTurn[];
};
export type CoachReply = { session: CoachSession; remembered: MemoryNote[] };
export type CoachTurnInput = {
  message?: string;
  results?: CoachResult[];
  pace?: CoachPace;
  finish?: boolean;
};

export type ChatMessage = { role: "user" | "assistant"; content: string };
export type ChatReply = {
  answer: string;
  sources: (Source & { ref: number })[];
  papers: Paper[];
};

export type Course = CourseSummary & {
  provider: string;
  documents: DocumentRef[];
  /** Papiers sur lesquels s'appuie le cours ([P1], [P2]… dans les leçons). */
  papers: Paper[];
  /** Niveaux du parcours, dans l'ordre (débutant → expert par défaut). */
  levels: CourseLevel[];
  /** Auteur seulement : étapes qu'il doit encore faire avant de pouvoir publier (null sinon). */
  author_steps_left?: number | null;
  /** Auteur seulement : pourquoi l'administrateur a retiré le cours du partage. */
  removed_reason: string | null;
  /** Auteurs : la dernière génération a été arrêtée ; ce qui a été abandonné ou gardé. */
  stopped?: string | null;
};

export type Lesson = {
  id: number;
  role: Role;
  course_id: number;
  course_title: string;
  level_id: number;
  level_title: string;
  level: Level;
  module_title: string;
  kind: LessonKind;
  title: string;
  summary: string;
  /** null tant que la leçon n'est pas générée, ou tant que l'examen est fermé. */
  blocks: Block[] | null;
  generating: boolean;
  /** Écrite depuis l'app d'IA de l'auteur : l'ouvrir ne lance pas son écriture. */
  claude_app?: boolean;
  /** Une suggestion acceptée modifie la leçon en ce moment (elle reste lisible). */
  updating: boolean;
  generation_error: string | null;
  /** Pas écrite parce qu'un auteur a arrêté la génération (pas une panne). */
  stopped?: boolean;
  locked: boolean;
  lock_reason: string | null;
  /** Test de section : sa première leçon, pour refaire la section après un échec. */
  section_first_lesson_id?: number | null;
  sources: Source[];
  /** IA qui a écrit la leçon (« Gemini · gemini-3.5-flash »). */
  generated_by: string | null;
  /** Cours à plusieurs auteurs : pseudo de celui dont l'IA l'a écrite. */
  written_by?: string | null;
  /** Relecture par l'IA de revue : visible par l'auteur seulement. */
  review: LessonReview | null;
  reviewed_by: string | null;
  review_error: string | null;
  /** Réécritures faites par l'IA qui a écrit la leçon, après relecture. */
  review_rewrites: number;
  reviewing: boolean;
  papers: LessonPaper[];
  completed: boolean;
  score_correct: number | null;
  score_total: number | null;
  passed: boolean | null;
  /** Mise à jour importante depuis que tu l'as faite (ton score est gardé) : tu peux la refaire. */
  updated: boolean;
  /** Pour un résumé express : null, et la suivante est la première leçon du niveau suivant. */
  previous_lesson_id: number | null;
  next_lesson_id: number | null;
  /** Dernière étape avant une séparation : la suite est un chemin à choisir, sur la page du cours. */
  choose_path?: boolean;
  /** Version réécrite pour ce compte (« Adapter pour moi »), null s'il n'en a pas. */
  adaptation: Adaptation | null;
  notions: string[];
  /** Étapes du module de la leçon, dans l'ordre (avancement affiché en haut de la leçon). */
  module_steps: LessonSummary[];
  /** Récompenses de l'étape qui vient d'être enregistrée (réponse de recordProgress). */
  reward?: Reward | null;
};

/** Maîtrise d'une notion, de « à venir » à « maîtrisé » (comme Khan Academy). */
export type Mastery = "a_venir" | "decouverte" | "competent" | "maitrise";
export const MASTERY_LABELS: Record<Mastery, string> = {
  a_venir: "À venir",
  decouverte: "Découverte",
  competent: "Compétent",
  maitrise: "Maîtrisé",
};
export type NotionState = { notion: string; mastery: Mastery };

/** Grands domaines de la carte du savoir (M03). */
export type Domain =
  "sciences" | "ingenierie" | "programmation" | "arts" | "langues" | "sciences_humaines" | "autre";
export const DOMAIN_LABELS: Record<Domain, string> = {
  sciences: "Sciences",
  ingenierie: "Ingénierie",
  programmation: "Programmation",
  arts: "Arts",
  langues: "Langues",
  sciences_humaines: "Sciences humaines",
  autre: "Autres savoirs",
};

export type MapCourse = {
  id: number;
  title: string;
  role: string;
  level: Level;
  level_end: Level;
  lessons_completed: number;
  lessons_total: number;
  next_lesson_id: number | null;
  notions: NotionState[];
};
export type MapDiscipline = { name: string; courses: MapCourse[]; public_courses: number };
/** `key` : un Domain, ou « non_classe » pour les cours d'avant la carte. */
export type MapDomain = { key: string; label: string; courses: number; disciplines: MapDiscipline[] };
export type KnowledgeMap = { domains: MapDomain[] };

export type DayGoal = { day: string; xp: number; goal: number; reached: boolean };
export type Streak = { current: number; best: number; freezes: number; active_today: boolean };
export type Badge = {
  code: string;
  title: string;
  description: string;
  icon: string;
  /** null : pas encore obtenu. */
  earned_at: string | null;
};
export type XPGain = { reason: string; label: string; amount: number };

/** Ce que rapporte une étape terminée ou une erreur revue (maquette M12). */
export type Reward = {
  xp: number;
  gains: XPGain[];
  total_xp: number;
  today: DayGoal;
  goal_just_reached: boolean;
  streak: Streak;
  /** Premier gain du jour : la série monte. */
  streak_extended: boolean;
  new_badges: Badge[];
  notions: NotionState[];
  new_mistakes: number;
  mistakes_fixed: number;
  /** Multiplicateur d'XP de l'étape (absent pour une révision). */
  factor?: XPFactor | null;
  /** Niveau du compte après ce gain, et s'il vient de monter. */
  player: Player;
  level_up: boolean;
  /** Quêtes du jour après ce gain, celles qui viennent d'être finies et leurs XP (en plus de `xp`). */
  quests: Quest[];
  quests_completed: string[];
  quest_xp: number;
};

/** Niveau du compte (XP en tout) : XP faits dans le niveau et XP qu'il demande. */
export type Player = { level: number; title: string; into: number; needed: number };

/** Quête du jour. */
export type Quest = {
  code: string;
  title: string;
  icon: string;
  target: number;
  progress: number;
  done: boolean;
  xp: number;
};

/** Multiplicateur d'XP : niveau du cours (×0,25 à ×2) fois difficulté du module (×0,8 à ×1,25). */
export type XPFactor = { value: number; level: Level; difficulty: Difficulty };

/** Barre du haut et accueil. */
export type LearningStats = {
  player: Player;
  quests: Quest[];
  total_xp: number;
  today: DayGoal;
  streak: Streak;
  badges: Badge[];
  mistakes_due: number;
  mistakes_open: number;
  /** Cartes de mémorisation déjà vues, à revoir maintenant. */
  cards_due: number;
  /** Seulement avec getBadges (calcul sur tous les cours suivis). */
  notions_mastered: number | null;
};

export type LearnerSettings = { daily_goal: number; timezone: string };

/** Ville trouvée pour choisir le fuseau ; reference : grande ville à la même heure. */
export type TimezoneMatch = { city: string; country: string; timezone: string; reference: string | null };

/** Résultat d'un exercice, pour le carnet d'erreurs. */
export type AnswerResult = { index: number; correct: boolean; given: string };

export type Mistake = {
  id: number;
  course_id: number;
  course_title: string;
  level_title: string;
  lesson_id: number;
  lesson_title: string;
  lesson_kind: LessonKind;
  notions: string[];
  /** Copie de l'exercice raté. */
  block: Block;
  given: string;
  status: "open" | "fixed";
  /** Bonnes réponses d'affilée en révision (2 : corrigée). */
  streak: number;
  times_wrong: number;
  /** Jour (AAAA-MM-JJ) où l'erreur revient. */
  due: string;
  due_today: boolean;
  created_at: string;
};

/** Carnet d'erreurs (maquette M13). */
export type MistakeBook = {
  due: Mistake[];
  later: Mistake[];
  fixed: Mistake[];
  fixed_total: number;
  by_notion: { notion: string; count: number }[];
};

export type CardGrade = "again" | "hard" | "good";
export type CardStatus = "new" | "learning" | "known";
/** Quand la carte reviendrait après une réponse : dans la séance (minutes) ou dans N jours. */
export type CardDelay = { minutes: number; days: number };

/** Carte de mémorisation (maquette M10) : question au recto, réponse au verso. */
export type Flashcard = {
  id: number;
  course_id: number;
  lesson_id: number | null;
  lesson_title: string | null;
  front: string;
  back: string;
  hint: string;
  notion: string | null;
  origin: "ai" | "user";
  /** Carte personnelle (vue par ce compte seulement). */
  mine: boolean;
  editable: boolean;
  status: CardStatus;
  due_at: string | null;
  next: Record<CardGrade, CardDelay>;
};

export type CardInput = { front: string; back: string; hint: string };

/** Paquet de cartes d'un cours. */
export type Deck = {
  course_id: number;
  course_title: string;
  role: string;
  cards: Flashcard[];
  counts: { new: number; learning: number; known: number };
  /** Cartes déjà vues à revoir maintenant. */
  due: number;
  /** Nouvelles cartes proposées à la prochaine séance. */
  new_in_session: number;
  upcoming: { day: string; count: number }[];
  lessons_written: number;
  lessons_without_cards: number;
  generating: boolean;
  error: string | null;
};

export type DeckSummary = {
  course_id: number;
  course_title: string;
  total: number;
  due: number;
  new: number;
  known: number;
};

export type CardReview = { card: Flashcard; practice: boolean; xp: number };

export type MistakeReview = { mistake: Mistake; practice: boolean; reward: Reward | null };

export type Adaptation = {
  /** running : réécriture en cours ; ready : `blocks` ; failed : voir `error`. */
  status: "running" | "ready" | "failed";
  request: string;
  error: string | null;
  blocks: Block[] | null;
  generated_at: string | null;
};

export type NoteKind = "preference" | "skill" | "difficulty" | "pedagogy" | "content";
export type MemoryNote = {
  id: number;
  kind: NoteKind;
  domain: string | null;
  text: string;
  /** user : écrit par le compte ; suggestion : suggestion acceptée ; assistant. */
  source: "user" | "suggestion" | "assistant";
  created_at: string;
};
export type SuggestionKind = "content" | "pedagogy";
export type SuggestionStatus = "pending" | "accepted" | "partial" | "rejected" | "failed";
export type Suggestion = {
  id: number;
  kind: SuggestionKind;
  text: string;
  course_id: number | null;
  lesson_id: number | null;
  domain: string | null;
  status: SuggestionStatus;
  reason: string | null;
  created_at: string;
  /** Mise à jour de la leçon d'après la suggestion acceptée ; null si pas demandée. */
  apply_status: "running" | "applied" | "unchanged" | "failed" | null;
  /** Ce qui a changé dans la leçon, ou l'erreur. */
  apply_note: string | null;
  /** Acceptée, sur une leçon que ce compte peut modifier. */
  can_apply: boolean;
};
export type Trust = { domain: string | null; score: number; reviewed: number; accepted: number };
export type CourseStats = {
  course_id: number;
  title: string;
  topic: string;
  level: Level;
  level_end: Level;
  role: Role;
  lessons_done: number;
  lessons_total: number;
  tests: { title: string; percent: number; passed: boolean }[];
};
export type Profile = {
  notes: MemoryNote[];
  courses: CourseStats[];
  trust: Trust[];
  trust_overall: Trust;
  suggestions: Suggestion[];
};
export type SuggestionInput = {
  kind: SuggestionKind;
  text: string;
  lessonId?: number;
  courseId?: number;
};
export type AssistantMessage = {
  id: number;
  role: "user" | "assistant";
  content: string;
  created_at: string;
};
export type AssistantReply = { message: AssistantMessage; remembered: MemoryNote[] };

export type ReviewIssue = {
  severity: "grave" | "moyen" | "mineur";
  /** Numéro du bloc concerné (à partir de 1), ou null pour toute la leçon. */
  block: number | null;
  problem: string;
  fix: string;
};
export type LessonReview = {
  verdict: "bon" | "a_ameliorer" | "a_reecrire";
  summary: string;
  issues: ReviewIssue[];
  suggestions: string[];
  exercise_ideas: { title: string; description: string; block_type: string }[];
  /** Relecture d'ensemble : avis sur tout ce qui a été lu d'un coup, et ce que c'était. */
  overview?: string;
  scope?: "section" | "niveau" | "cours";
};

/** Type de fournisseur d'IA qu'un compte peut configurer. */
export type ProviderKind = {
  name: string;
  label: string;
  /** "required" ou "optional" */
  secret: string;
  secret_label: string;
  /** Libellé de l'adresse à saisir ; null : adresse fixe. */
  url_label: string | null;
  default_url: string | null;
  /** Modèle proposé ("" : à saisir). */
  default_model: string;
  help_url: string | null;
  hint: string;
  /** Modèles connus, proposés à la saisie. */
  models: string[];
  /** Peut se partager avec un ami (clés API seulement). */
  shareable: boolean;
};
export type AIConnection = {
  id: number;
  kind: string;
  /** Nom choisi par l'utilisateur ("" : nom du fournisseur). */
  label: string;
  /** Modèle par défaut ; un rôle peut en choisir un autre avec la même clé. */
  model: string;
  base_url: string | null;
  /** 4 derniers caractères du secret enregistré. */
  secret_hint: string | null;
  complete: boolean;
  /** Modèles à proposer (seulement ceux que l'ami permet, s'il la prête). */
  models: string[];
  /** Pseudo de l'ami qui partage cette connexion ; null : connexion du compte. */
  shared_by: string | null;
  /** Session GPU (ovh_gpu) : GPU choisi (« auto » ou nom OVH) et durée en heures. */
  options?: GpuOptions | null;
};
export type GpuOptions = { flavor: string; hours: number };
/** Modèles permis sur une IA prêtée : tous, seulement `models`, ou tous sauf `models`. */
export type ModelRule = { models_mode: "all" | "only" | "except"; models: string[] };
/** Partage d'une connexion : `username` est l'autre compte (invité ou propriétaire). */
export type AIShare = ModelRule & {
  id: number;
  connection_id: number;
  username: string;
  connection: string;
  /** Dollars par mois. */
  limit_usd: number;
  /** Dépensé depuis le 1er du mois. */
  spent_usd: number;
  accepted: boolean;
  paused: boolean;
  created_at: string;
};
export type AIShares = { given: AIShare[]; received: AIShare[] };
/** Secret absent : inchangé ; chaîne vide : supprimé. */
export type ConnectionInput = {
  label?: string;
  model: string;
  base_url?: string | null;
  secret?: string;
  options?: GpuOptions;
};
/** Rôles : main (plan, examen, tuteur), light (leçons simples), review (relecture). */
export type AIRoleName = "main" | "light" | "review";
export type AIRoleChoice = { connection_id: number; model: string | null };
export type AppSettings = {
  kinds: ProviderKind[];
  connections: AIConnection[];
  roles: Partial<Record<AIRoleName, AIRoleChoice>>;
  /** IA réellement utilisée par rôle : « Connexion · modèle ». */
  active: Partial<Record<AIRoleName, string>>;
  /** Rôles choisis mais inutilisables, avec la cause. */
  errors: Partial<Record<AIRoleName, string>>;
  /** Niveaux confiés d'office à l'IA économique : de… à… */
  light_min_level: Level;
  light_max_level: Level;
  /** L'IA principale peut confier d'autres modules simples à l'IA économique (jamais expert). */
  light_auto: boolean;
  review_auto: boolean;
  /** Tours « relecture → corrections par l'IA qui a écrit » (0 : relecture seule). */
  review_iterations: number;
  /** Ce que la revue lit d'un coup (et attend d'avoir en entier). */
  review_scope: ReviewScope;
  /** Ce qu'une demande d'écriture génère. */
  generation_unit: GenerationUnit;
  /**
   * IA de secours classées, de la plus forte à la plus faible : quand l'IA d'un rôle échoue,
   * on essaie celles placées plus bas, puis plus haut si `fallback_up`.
   */
  fallbacks: AIFallback[];
  /** false : liste par défaut (modèle de base de chaque connexion), pas encore classée. */
  fallback_custom: boolean;
  fallback_enabled: boolean;
  fallback_up: boolean;
  /** IA par défaut des assistants, prises dans `fallbacks` (absente : celle d'avant dans la chaîne). */
  uses: Partial<Record<AssistantUse, AIRoleChoice>>;
  can_store_keys: boolean;
};
/**
 * Assistants qui ont leur IA par défaut : l'assistant (discussion), la révision avec l'assistant,
 * et la révision d'un cours « Révision d'examen » (sans choix : celle de la révision, puis l'IA
 * principale).
 */
/** IA par défaut des assistants ; « coach » sert aussi aux cours « Révision d'examen ». */
export type AssistantUse = "assistant" | "coach";
/** Une IA de la liste de secours ; `label` : « Connexion · modèle » ; `provider` : fournisseur. */
export type AIFallback = { connection_id: number; model: string; label: string; provider: string };
/** IA choisie dans une discussion (une de la liste du compte). */
export type AIPick = { connection_id: number; model: string };
/** Ce qu'une IA de la liste peut tenir : un rôle ou un assistant. */
export type AIHolder = AIRoleName | AssistantUse;
export type FallbacksInput = {
  /** `roles` : rôles et assistants tenus par cette IA. */
  entries: { connection_id: number; model: string; roles: AIHolder[] }[];
  enabled: boolean;
  allow_up: boolean;
};
/** Ce que l'IA de revue lit d'un coup ; sauf « lecon », elle attend que tout soit écrit. */
export type ReviewScope = "lecon" | "section" | "niveau" | "cours";
/** Ce qu'une demande d'écriture génère : la leçon, sa section ou son niveau. */
export type GenerationUnit = "lecon" | "section" | "niveau";
/** Réglages de l'écriture et de la relecture, sans le choix des IA. */
export type AIOptionsInput = {
  light_min_level: Level;
  light_max_level: Level;
  light_auto: boolean;
  review_auto: boolean;
  review_iterations: number;
  review_scope: ReviewScope;
  generation_unit: GenerationUnit;
};
/** Nombre maximal de tours de relecture (comme le serveur). */
export const MAX_REVIEW_ITERATIONS = 5;
/** Paramètres avancés d'un cours : un champ absent reprend le réglage du compte. */
export type CourseAIOptions = Partial<Record<AIRoleName, AIRoleChoice>> & {
  use_light?: boolean;
  use_review?: boolean;
  light_min_level?: Level;
  light_max_level?: Level;
  light_auto?: boolean;
  review_auto?: boolean;
  review_iterations?: number;
  review_scope?: ReviewScope;
  generation_unit?: GenerationUnit;
};
export type ConnectionTest = { ok: boolean; message: string };
/** Modèles donnés par le fournisseur ; `error` : pourquoi la liste manque. */
export type ProviderModels = {
  models: string[];
  error: string | null;
  /** Tarif de celui qui paie, par nom de modèle ; absent : inconnu. */
  prices: Record<string, TokenPrice>;
};
/** Dollars pour un million de tokens lus et écrits. */
export type TokenPrice = { input_per_mtok: number; output_per_mtok: number };
/** Règles du site, connues avant d'avoir un compte. */
export type AuthOptions = {
  password_min_length: number;
  weak_passwords_allowed: boolean;
  providers: LoginService[];
};

/** `username` : pseudo montré aux autres comptes ; null : AuthProvider le demande avant tout. */
export type User = {
  id: number;
  email: string;
  username: string | null;
  is_admin: boolean;
  /** L'administrateur a bloqué le partage de ce compte. */
  sharing_blocked: boolean;
  /** Peut préparer le défi et écrire des questions (l'administrateur, ou qui il a choisi). */
  quiz_editor: boolean;
  /** Faux : compte créé avec un service (Google…), sans mot de passe. */
  has_password: boolean;
};

/** Coûts des IA (montants en dollars, comme les fournisseurs les facturent). */
export type CostTotals = {
  calls: number;
  input_tokens: number;
  output_tokens: number;
  /** Dépensé avec des clés API. */
  cost_usd: number;
  /** Inclus dans un abonnement (équivalent au tarif de l'API, déjà payé). */
  included_usd: number;
  /** Payé par quelqu'un d'autre (IA partagée). */
  offered_usd: number;
  /** Appels d'un modèle sans tarif connu (jetons comptés, pas le prix). */
  unpriced_calls: number;
  /** Estimation (ordre de grandeur) de l'énergie et des émissions, voir CarbonInfo. */
  energy_wh: number;
  co2_g: number;
};
/** Hypothèses de l'estimation carbone (backend/app/usage/carbon.py). */
export type CarbonInfo = {
  method_date: string;
  /** Intensité carbone de l'électricité (g CO2e par kWh). */
  grid_g_per_kwh: number;
  /** Énergie par millier de jetons écrits, selon la taille du modèle. */
  wh_per_ktok: Record<"small" | "medium" | "large", number>;
  /** Part d'un jeton écrit que coûte un jeton lu. */
  input_share: number;
  sources: { title: string; url: string }[];
};
export type CostPurpose = { purpose: string; label: string; totals: CostTotals };
export type CostSummary = {
  currency: "USD";
  prices_date: string;
  days: number | null;
  /** Date du jour (UTC), fin du graphique par jour. */
  today: string;
  total: CostTotals;
  outside_courses: CostTotals;
  providers: {
    kind: string;
    connection: string;
    // Connexion du compte (null : appels anciens, regroupés par nom) ; un renommage garde la ligne.
    connection_id: number | null;
    subscription: boolean;
    totals: CostTotals;
    models: { model: string; totals: CostTotals }[];
  }[];
  courses: {
    course_id: number;
    title: string;
    exists: boolean;
    totals: CostTotals;
    levels: { level_id: number | null; title: string; level: Level | null; totals: CostTotals }[];
    purposes: CostPurpose[];
  }[];
  purposes: CostPurpose[];
  daily: { day: string; totals: CostTotals }[];
  /** Dépensé par d'autres avec les connexions du compte. */
  shared: { username: string; connection: string; calls: number; cost_usd: number }[];
  unpriced_models: string[];
  carbon: CarbonInfo;
};
export type AIRoleKey = "main" | "light" | "review";
export type CostEstimateLine = {
  role: AIRoleKey;
  label: string;
  model: string;
  calls: number;
  input_tokens: number;
  output_tokens: number;
  /** null : modèle sans tarif connu. */
  cost_usd: number | null;
  included: boolean;
  co2_g: number;
};
export type CostEstimatePart = {
  input_tokens: number;
  output_tokens: number;
  cost_usd: number;
  included_usd: number;
  energy_wh: number;
  co2_g: number;
  unpriced_models: string[];
  lines: CostEstimateLine[];
};
export type CostEstimate = {
  currency: "USD";
  prices_date: string;
  /** Découpage et plans des niveaux (lancés à la création). */
  plan: CostEstimatePart;
  /** Tout le cours (leçons, tests, résumés, examens, relectures). */
  full: CostEstimatePart;
  /** Ce que la création lance avec les options choisies. */
  now: CostEstimatePart;
  levels: number;
  steps_per_level: Record<string, number>;
  basis: "history" | "mixed" | "defaults";
  carbon: CarbonInfo;
};
export type ModelPrice = { model: string; input_per_mtok: number; output_per_mtok: number };
export type ModelPrices = {
  prices_date: string;
  /** Tarifs relevés automatiquement ; false : ceux livrés avec Cursus. */
  automatic: boolean;
  builtin: ModelPrice[];
  custom: ModelPrice[];
};

/** Événement émis quand l'API répond 401 : la session a expiré ou n'existe pas. */
export const UNAUTHORIZED_EVENT = "cursus:unauthorized";

export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

/** Tâche d'un script de l'IA sur une instance OVH jetable (INS-*, administrateur). */
export type CloudJob = {
  id: number;
  purpose: "script" | "gpu";
  status:
    "proposed" | "pending" | "creating" | "running" | "stopping" | "done" | "failed" | "rejected" | "expired";
  model: string | null;
  endpoint: string | null;
  minutes: number;
  packages: string[];
  estimate_eur: number;
  cost_eur: number | null;
  error: string | null;
  created_at: string;
  ended_at: string | null;
  script: string;
  result: {
    exit_code: number;
    stdout: string;
    stderr: string;
    error?: string;
    files: Record<string, string>;
  } | null;
  /** GPU d'OVH d'une session (nom, « h100-380 »). */
  flavor: string | null;
  /** Démarrage prévu (minutes) d'une session GPU. */
  start_minutes: number;
  connection_id: number | null;
  /** « admin » : lancée à la main ; « ia » : demandée par une IA. */
  origin: string;
  reason: string | null;
};

export type GpuFlavor = {
  name: string;
  label: string;
  vram_gb: number;
  eur_per_hour: number;
  allowed: boolean;
};
export type GpuModel = {
  repo: string;
  label: string;
  params_b: number;
  weights_gb: number;
  need_gb: number;
  start_minutes: number;
};
/** GPU retenu pour un modèle, avec prix et démarrage estimés. */
export type GpuPlan = {
  model: string;
  weights_gb: number | null;
  need_gb: number | null;
  flavor: string | null;
  flavor_label: string | null;
  auto: boolean;
  eur_per_hour: number | null;
  start_minutes: number;
  start_eur: number | null;
  error: string | null;
};

export type CloudOverview = {
  provider: string;
  ready: boolean;
  region: string;
  eur_per_hour: number;
  month_spent_eur: number;
  monthly_cap_eur: number;
  max_minutes: number;
  packages: string[];
  /** Paquets en plus sur une instance GPU (calcul en parallèle). */
  gpu_packages: string[];
  gpu_setup_minutes: number;
  gpu_ready: boolean;
  gpu_max_hours: number;
  gpu_flavors: GpuFlavor[];
  gpu_models: GpuModel[];
  prices_date: string;
  /** Instances demandées par une IA lancées sans validation sous `auto_max_eur`. */
  auto_approve: boolean;
  auto_max_eur: number;
  jobs: CloudJob[];
};

/** Correction d'une réponse ouverte par l'IA (backend `courses.grading.GradeOut`). */
export type OpenAnswerGrade = {
  points: { index: number; status: "trouve" | "partiel" | "manque"; comment: string }[];
  extra: string[];
  overanalysis: string[];
  errors: string[];
  method: "bonne" | "a_ameliorer" | "absente";
  method_comment: string;
  score: number;
  confidence: "haute" | "moyenne" | "basse";
  doubts: string[];
  summary: string;
  found: number;
  partial: number;
  missed: number;
  total: number;
  correct: boolean;
};

/** Estimation d'une préparation approfondie (pire cas : toutes les étapes). */
export type WorkshopEstimate = {
  ai: string;
  steps: number;
  input_tokens: number;
  output_tokens: number;
  cost_usd: number | null;
  included: boolean;
  minutes_min: number;
  minutes_max: number;
};
export type WorkshopStep = {
  action: "info" | "zoom" | "enhance" | "finish";
  args?: Record<string, number | string> | null;
  thought?: string;
  result?: string;
  finding?: string;
  doubts?: string[];
};
/** Préparation approfondie d'un exercice (atelier), visible de l'auteur seulement. */
export type Workshop = {
  id: number;
  lesson_id: number;
  block_index: number;
  status: "proposed" | "running" | "done" | "failed" | "declined";
  reason: string;
  estimate: WorkshopEstimate;
  steps: WorkshopStep[];
  error: string | null;
  finished_at: string | null;
};

/** Exercices avec l'assistant (EXE-*). */
export type ExerciseStatus = "a_faire" | "en_cours" | "fait";
/** sujet : énoncé, données, consignes (partagés avec le cours) ; travail : à l'élève seul. */
export type ExerciseFileRole = "sujet" | "travail";
export type ExerciseSummary = {
  id: number;
  course_id: number;
  title: string;
  statement: string;
  module_id: number | null;
  /** Chapitre trouvé par l'IA (vrai) ou choisi à la main (faux). */
  module_auto: boolean;
  follows_id: number | null;
  /** À ce compte (modifiable) ; sinon il vient de l'auteur du cours. */
  mine: boolean;
  status: ExerciseStatus;
  file_count: number;
  message_count: number;
  created_at: string;
};
export type ExerciseFile = {
  id: number;
  role: ExerciseFileRole;
  filename: string;
  kind: string;
  media_type: string;
  size: number;
  /** Texte lisible (code, PDF…) ; sinon binaire. */
  readable: boolean;
  mine: boolean;
  created_at: string;
};
export type ExerciseToolRun = { tool: string; args: Record<string, unknown>; output: string };
export type ExerciseMessage = {
  id: number;
  role: "user" | "assistant";
  content: string;
  /** Élève : solution demandée ; assistant : solution donnée. */
  solution: boolean;
  tools: ExerciseToolRun[];
  created_at: string;
};
export type Person = { id: number; email: string };
export type ExerciseDetail = ExerciseSummary & {
  files: ExerciseFile[];
  messages: ExerciseMessage[];
  shared_with: Person[];
  shared_by: Person[];
};
export type ExerciseInput = {
  title: string;
  statement?: string;
  module_id?: number | null;
  follows_id?: number | null;
};
export type ExerciseChatReply = {
  question: ExerciseMessage;
  answer: ExerciseMessage;
  offer_solution: boolean;
  status: ExerciseStatus;
};
export type SharedWork = {
  owner: Person;
  status: ExerciseStatus;
  files: ExerciseFile[];
  messages: ExerciseMessage[];
};

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

async function request<T>(
  path: string,
  init?: RequestInit,
  fetchImpl: typeof fetch = fetch,
  json = true,
): Promise<T> {
  let response: Response;
  try {
    response = await fetchImpl(`${API_URL}${path}`, {
      cache: "no-store",
      // Cookie de session (même origine en production, autre port en développement).
      credentials: "include",
      ...init,
      headers: json ? { "Content-Type": "application/json", ...init?.headers } : init?.headers,
    });
  } catch {
    throw new ApiError(0, "L'API est injoignable. Le backend est-il lancé ?");
  }
  if (response.status === 401 && !path.startsWith("/api/auth/") && typeof window !== "undefined") {
    window.dispatchEvent(new Event(UNAUTHORIZED_EVENT));
  }
  if (!response.ok) {
    let detail = `Erreur ${response.status}`;
    try {
      const body = await response.json();
      if (typeof body.detail === "string") detail = body.detail;
    } catch {
      /* corps non JSON : on garde le message générique */
    }
    throw new ApiError(response.status, detail);
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

function roomBody(s: RoomSettings): string {
  const { kind, theme, subject, difficulty, question_count, seconds, reveal_seconds, shared_ai } = s;
  return JSON.stringify({
    kind,
    theme,
    subject,
    difficulty,
    question_count,
    seconds,
    reveal_seconds,
    shared_ai,
  });
}

export const api = {
  listCourses: () => request<CourseSummary[]>("/api/courses"),
  listCoach: (courseId: number) => request<CoachSummary[]>(`/api/courses/${courseId}/coach`),
  startCoach: (
    courseId: number,
    body: {
      level_id: number | null;
      module_id?: number | null;
      pace: CoachPace;
      goal: string;
      /** Le point de départ sur tout le cours (sans level_id ni module_id). */
      point?: boolean;
      ai?: AIPick | null;
    },
  ) => request<CoachReply>(`/api/courses/${courseId}/coach`, { method: "POST", body: JSON.stringify(body) }),
  getCoach: (id: number) => request<CoachSession>(`/api/coach/${id}`),
  playCoach: (id: number, body: CoachTurnInput) =>
    request<CoachReply>(`/api/coach/${id}/turns`, { method: "POST", body: JSON.stringify(body) }),
  deleteCoach: (id: number) => request<void>(`/api/coach/${id}`, { method: "DELETE" }),
  setCoachAI: (id: number, ai: AIPick | null) =>
    request<CoachSession>(`/api/coach/${id}/ai`, { method: "PUT", body: JSON.stringify({ ai }) }),
  gradeCoachAnswer: (id: number, index: number, answer: string) =>
    request<OpenAnswerGrade>(`/api/coach/${id}/open-answer`, {
      method: "POST",
      body: JSON.stringify({ index, answer }),
    }),
  writeSheet: (id: number, ask = "") =>
    request<CoachSession>(`/api/coach/${id}/sheet`, {
      method: "POST",
      body: JSON.stringify({ request: ask }),
    }),
  newMini: (id: number) => request<CoachSession>(`/api/coach/${id}/mini`, { method: "POST" }),
  /** Réponses données au test du mini cours, dans l'ordre : le serveur les corrige. */
  miniResult: (id: number, answers: string[]) =>
    request<{ correct: number; total: number; best: boolean; session: CoachSession }>(
      `/api/coach/${id}/mini/result`,
      { method: "POST", body: JSON.stringify({ answers }) },
    ),
  /** Crée le cours ; le plan est écrit en arrière-plan (suivre `status`). */
  createCourse: ({
    topic,
    format = "parcours",
    documentIds = [],
    generateAll = false,
    usePapers = false,
    brief,
    aiOptions = null,
    claudeApp = false,
  }: CourseInput) =>
    request<Course>(claudeApp ? "/api/claude/courses" : "/api/courses", {
      method: "POST",
      body: JSON.stringify({
        topic,
        format,
        document_ids: documentIds,
        generate_all: generateAll,
        use_papers: usePapers,
        brief: brief?.trim() || null,
        ai_options: aiOptions,
      }),
    }),
  /** Un tour de la discussion de cadrage ; `finish` demande le résumé tout de suite. */
  /** Un tour du cadrage avant la création ; l'IA lit les documents choisis (`documentIds`). */
  frameCourse: (topic: string, messages: FramingMessage[], finish = false, documentIds: number[] = []) =>
    request<FramingTurn>("/api/courses/framing", {
      method: "POST",
      body: JSON.stringify({ topic, messages, finish, document_ids: documentIds }),
    }),
  /** Un tour de la discussion pour régénérer un cours : tu écris en premier (rien n'est enregistré). */
  reframeCourse: (id: number, messages: FramingMessage[], finish = false) =>
    request<FramingTurn>(`/api/courses/${id}/reframe`, {
      method: "POST",
      body: JSON.stringify({ messages, finish }),
    }),
  /** Relit les pages web du cours et dit lesquelles ont changé depuis leur import. */
  checkSources: (id: number) =>
    request<SourceCheck[]>(`/api/courses/${id}/sources/check`, { method: "POST" }),
  /** Régénère le cours : leçons et progressions sont remplacées, sauf ce que l'IA garde. */
  regenerateCourse: (id: number, body: RegenerateBody, claudeApp = false) =>
    request<Course>(`/api/courses/${id}/${claudeApp ? "claude/reorient" : "reorient"}`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  claudeConnector: () => request<ClaudeConnector>("/api/claude"),
  /** Coupe l'accès de toutes les apps à ce compte. */
  disconnectClaude: () => request<ClaudeConnector>("/api/claude", { method: "DELETE" }),
  claudeWriting: (courseId: number) => request<ClaudeWriting>(`/api/courses/${courseId}/claude`),
  /** Qui écrit la suite du cours : l'app de l'élève, ou les IA de Réglages. */
  setClaudeWriter: (courseId: number, claudeApp: boolean) =>
    request<Course>(`/api/courses/${courseId}/claude`, {
      method: "PUT",
      body: JSON.stringify({ claude_app: claudeApp }),
    }),
  stopClaude: (courseId: number) =>
    request<Course>(`/api/courses/${courseId}/claude/stop`, { method: "POST" }),
  /** Qui demande l'accès, avant l'accord (erreur : app inconnue de Cursus). */
  askingApp: (clientId: string, redirectUri: string) =>
    request<AskingApp>(
      `/api/oauth/app?${new URLSearchParams({ client_id: clientId, redirect_uri: redirectUri })}`,
    ),
  /** Accord ou refus donné à l'app ; renvoie l'adresse où retourner. */
  authorizeClaude: (body: ClaudeAccessRequest, approve: boolean) =>
    request<{ redirect_to: string }>("/api/oauth/authorize", {
      method: "POST",
      body: JSON.stringify({ ...body, approve }),
    }),
  /** Génère tout ce qui manque (ou relance un plan raté), en arrière-plan. */
  generateCourse: (id: number) => request<Course>(`/api/courses/${id}/generate`, { method: "POST" }),
  /** Génère tout ce qui manque dans un niveau (ou relance son plan raté), en arrière-plan. */
  /** Arrête tout ce que l'IA écrit ou relit sur le cours ; ce qui est écrit reste. */
  stopGeneration: (id: number) => request<Course>(`/api/courses/${id}/stop`, { method: "POST" }),
  generateLevel: (courseId: number, levelId: number) =>
    request<Course>(`/api/courses/${courseId}/levels/${levelId}/generate`, { method: "POST" }),
  getCourse: (id: number) => request<Course>(`/api/courses/${id}`),
  /** Cours en chapitres : lève (ou remet) l'ordre imposé, pour ce compte. */
  setUnlocked: (id: number, unlocked: boolean) =>
    request<Course>(`/api/courses/${id}/unlock`, { method: "PUT", body: JSON.stringify({ unlocked }) }),
  /** Idées de sujets d'après les cours du compte ; `refresh` : en demander d'autres. */
  courseIdeas: (refresh = false, place: IdeasPlace | null = null) =>
    request<CourseIdeas>(`/api/courses/ideas${ideasQuery(refresh, place)}`),
  /** Idées gardées pour plus tard, les plus récentes d'abord. */
  savedIdeas: () => request<SavedIdea[]>("/api/ideas"),
  /** Garde une idée (déjà gardée : la renvoie, sans doublon). */
  saveIdea: (idea: SavedIdeaInput) =>
    request<SavedIdea>("/api/ideas", { method: "POST", body: JSON.stringify(idea) }),
  deleteIdea: (id: number) => request<void>(`/api/ideas/${id}`, { method: "DELETE" }),
  getCourseSources: (id: number) => request<CourseSources>(`/api/courses/${id}/sources`),
  rankCourseSources: (id: number) =>
    request<CourseSources>(`/api/courses/${id}/sources/rank`, { method: "POST" }),
  deleteCourse: (id: number) => request<void>(`/api/courses/${id}`, { method: "DELETE" }),
  getLesson: (id: number) => request<Lesson>(`/api/lessons/${id}`),
  /** Note qu'un résumé express a été affiché : il ouvre l'examen du niveau (NIV-06). */
  markSeen: (id: number) => request<void>(`/api/lessons/${id}/seen`, { method: "POST" }),
  /** Lance la génération en arrière-plan ; renvoie la leçon (generating: true) ou son contenu. */
  generateLesson: (id: number, force = false) =>
    request<Lesson>(`/api/lessons/${id}/generate${force ? "?force=true" : ""}`, { method: "POST" }),
  /** Réécrit la leçon en tenant compte de sa dernière relecture. */
  rewriteWithReview: (id: number) =>
    request<Lesson>(`/api/lessons/${id}/generate?apply_review=true`, { method: "POST" }),
  /** Lance la relecture par l'IA de revue (en arrière-plan : suivre `reviewing`). */
  reviewLesson: (id: number) => request<Lesson>(`/api/lessons/${id}/review`, { method: "POST" }),
  /** Cherche de vrais papiers pour la leçon (« pour aller plus loin »). */
  suggestPapers: (id: number) => request<Lesson>(`/api/lessons/${id}/papers`, { method: "POST" }),
  /** Enregistre le score ; `answers` alimente le carnet d'erreurs. Renvoie `reward`. */
  recordProgress: (
    id: number,
    correct: number,
    total: number,
    answers: AnswerResult[] = [],
    adapted = false,
  ) =>
    request<Lesson>(`/api/lessons/${id}/progress`, {
      method: "POST",
      body: JSON.stringify({ correct, total, answers, adapted }),
    }),
  getLearning: () => request<LearningStats>("/api/learning"),
  /** Comme getLearning, avec les badges mérités recalculés et les notions maîtrisées. */
  getBadges: () => request<LearningStats>("/api/learning/badges"),
  getMap: () => request<KnowledgeMap>("/api/map"),
  /** L'auteur range son cours sur la carte du savoir. */
  classifyCourse: (id: number, domain: Domain, discipline: string) =>
    request<{ domain: Domain; discipline: string }>(`/api/courses/${id}/classification`, {
      method: "PUT",
      body: JSON.stringify({ domain, discipline }),
    }),
  getLearnerSettings: () => request<LearnerSettings>("/api/learning/settings"),
  saveLearnerSettings: (settings: LearnerSettings) =>
    request<LearnerSettings>("/api/learning/settings", { method: "PUT", body: JSON.stringify(settings) }),
  searchTimezones: (q: string) =>
    request<TimezoneMatch[]>(`/api/learning/timezones?q=${encodeURIComponent(q)}`),
  getMistakes: (courseId?: number) =>
    request<MistakeBook>(`/api/mistakes${courseId ? `?course_id=${courseId}` : ""}`),
  /** Correction par l'IA du compte d'une question ouverte de cette leçon (ou du carnet). */
  gradeOpenAnswer: (lessonId: number, block: OpenAnswerBlock, answer: string) =>
    request<OpenAnswerGrade>(`/api/lessons/${lessonId}/open-answer`, {
      method: "POST",
      body: JSON.stringify({ block, answer }),
    }),
  listWorkshops: (lessonId: number) => request<Workshop[]>(`/api/lessons/${lessonId}/workshops`),
  startWorkshop: (id: number) => request<Workshop>(`/api/workshops/${id}/start`, { method: "POST" }),
  declineWorkshop: (id: number) => request<Workshop>(`/api/workshops/${id}/decline`, { method: "POST" }),
  getWorkshopSettings: () => request<{ auto: boolean }>("/api/settings/workshop"),
  saveWorkshopSettings: (auto: boolean) =>
    request<{ auto: boolean }>("/api/settings/workshop", { method: "PUT", body: JSON.stringify({ auto }) }),
  reviewMistake: (id: number, correct: boolean, given = "") =>
    request<MistakeReview>(`/api/mistakes/${id}/review`, {
      method: "POST",
      body: JSON.stringify({ correct, given }),
    }),
  getCulture: () => request<CultureOverview>("/api/culture"),
  /** Nouvelle partie de culture G (l'IA écrit des questions s'il en manque : quelques secondes). */
  createQuiz: (body: QuizRequest) =>
    request<Quiz | Preparation>("/api/culture/quizzes", { method: "POST", body: JSON.stringify(body) }),
  getPreparation: (id: string) => request<Preparation>(`/api/culture/preparations/${id}`),
  getBank: () => request<Bank>("/api/culture/bank"),
  /** Ajoute des questions à la banque commune, en arrière-plan (CUL-15). */
  fillBank: (body: BankRequest) =>
    request<BankJob>("/api/culture/bank", { method: "POST", body: JSON.stringify(body) }),
  /** Coût estimé d'un nombre de questions choisi librement (CUL-20). */
  bankCost: (count: number) => request<BankOption>(`/api/culture/bank/cost?count=${count}`),
  setContribution: (on: boolean) =>
    request<void>("/api/culture/bank/contribution", { method: "PUT", body: JSON.stringify({ on }) }),
  /** Sujets précis existants dont un nom contient ces mots (CUL-21). */
  searchSubjects: (q: string) =>
    request<{ total: number; subjects: CultureSubject[] }>(
      `/api/culture/subjects?q=${encodeURIComponent(q)}`,
    ),
  stopBank: () => request<BankJob>("/api/culture/bank/stop", { method: "POST" }),
  dismissBankReport: () => request<void>("/api/culture/bank/report", { method: "DELETE" }),
  /** Atelier des rédacteurs (CUL-25, CUL-26). */
  getEditor: () => request<Editor>("/api/culture/editor"),
  arrangeDaily: (body: { day: string; before: number[]; question_ids: number[] }) =>
    request<Editor>("/api/culture/editor/daily", { method: "PUT", body: JSON.stringify(body) }),
  addToDaily: (body: { day: string; question_ids: number[]; replace?: number }) =>
    request<Editor>("/api/culture/editor/daily/questions", { method: "POST", body: JSON.stringify(body) }),
  drawDaily: (day: string) =>
    request<Editor>("/api/culture/editor/daily/draw", { method: "POST", body: JSON.stringify({ day }) }),
  askEditorQuestions: (body: { subject?: string; theme?: string; difficulty?: number }) =>
    request<Editor>("/api/culture/editor/write", { method: "POST", body: JSON.stringify(body) }),
  assistQuestion: (body: { kind: "complete" | "fix"; draft: Draft; edits?: number }) =>
    request<Editor>("/api/culture/editor/assist", { method: "POST", body: JSON.stringify(body) }),
  saveQuestion: (body: SaveRequest) =>
    request<Editor>("/api/culture/editor/save", { method: "POST", body: JSON.stringify(body) }),
  forgetEditorJob: () => request<void>("/api/culture/editor/job", { method: "DELETE" }),
  editorCategories: (q: string) =>
    request<{ exact: boolean; categories: KnownCategory[] }>(
      `/api/culture/editor/categories?q=${encodeURIComponent(q)}`,
    ),
  editorQuestions: (where: { mine: boolean; theme: string; q: string; offset: number }) => {
    const params = new URLSearchParams({ ...where, mine: String(where.mine), offset: String(where.offset) });
    return request<{ total: number; questions: EditorQuestion[] }>(`/api/culture/editor/questions?${params}`);
  },
  getQuiz: (id: number) => request<Quiz>(`/api/culture/quizzes/${id}`),
  answerQuiz: (id: number, questionId: number, choice: number) =>
    request<AnswerOut>(`/api/culture/quizzes/${id}/answers`, {
      method: "POST",
      body: JSON.stringify({ question_id: questionId, choice }),
    }),
  rateQuestion: (id: number, rating: Rating | null) =>
    request<{ rating: Rating | null }>(`/api/culture/questions/${id}/rating`, {
      method: "PUT",
      body: JSON.stringify({ rating }),
    }),
  /** Questions notées « intéressant », avec leurs réponses (CUL-28). */
  getInteresting: (where: { q: string; theme: string; limit: number }) =>
    request<InterestingList>(
      `/api/culture/questions/interesting?${new URLSearchParams({ ...where, limit: String(where.limit) })}`,
    ),
  reportQuestion: (id: number, reason: string) =>
    request<{ hidden: boolean }>(`/api/culture/questions/${id}/report`, {
      method: "POST",
      body: JSON.stringify({ reason }),
    }),
  /** Pseudos qui commencent par `q` (2 caractères au moins). */
  searchPlayers: (q: string) => request<string[]>(`/api/players?q=${encodeURIComponent(q)}`),
  getFriends: () => request<Friends>("/api/friends"),
  /** Demande d'ami par pseudo (accepte celle déjà reçue de cette personne). */
  askFriend: (username: string) =>
    request<Friends>("/api/friends", { method: "POST", body: JSON.stringify({ username }) }),
  acceptFriend: (id: number) => request<Friends>(`/api/friends/${id}/accept`, { method: "POST" }),
  declineFriend: (id: number) => request<Friends>(`/api/friends/${id}/decline`, { method: "POST" }),
  /** Retire un ami, ou annule une demande envoyée. */
  removeFriend: (id: number) => request<Friends>(`/api/friends/${id}`, { method: "DELETE" }),
  getLeaderboard: (board: Board, period: Period, scope: Scope = "friends") =>
    request<Leaderboard>(`/api/leaderboard?board=${board}&period=${period}&scope=${scope}`),
  /** Apparaître (ou non) dans le classement de tout le site. */
  joinSiteRanking: (joined: boolean) =>
    request<void>("/api/leaderboard/site", { method: "PUT", body: JSON.stringify({ joined }) }),
  getRooms: () => request<RoomsOverview>("/api/rooms"),
  createRoom: (settings: RoomSettings) =>
    request<Room>("/api/rooms", { method: "POST", body: roomBody(settings) }),
  /** État d'un salon ; à relire en continu (voir useRoom), c'est ce qui fait avancer la partie. */
  getRoom: (code: string) => request<Room>(`/api/rooms/${code}`),
  configureRoom: (code: string, settings: RoomSettings) =>
    request<Room>(`/api/rooms/${code}`, { method: "PUT", body: roomBody(settings) }),
  joinRoom: (code: string) => request<Room>(`/api/rooms/${code}/join`, { method: "POST" }),
  leaveRoom: (code: string) => request<void>(`/api/rooms/${code}/leave`, { method: "POST" }),
  inviteToRoom: (code: string, username: string) =>
    request<void>(`/api/rooms/${code}/invites`, { method: "POST", body: JSON.stringify({ username }) }),
  declineRoom: (code: string) => request<void>(`/api/rooms/${code}/decline`, { method: "POST" }),
  startRoom: (code: string) => request<Room>(`/api/rooms/${code}/start`, { method: "POST" }),
  /** « Mon IA participe » (salon participatif) ; `limit` en dollars, null : sans limite. */
  shareAIInRoom: (code: string, on: boolean, limit: number | null) =>
    request<Room>(`/api/rooms/${code}/ai`, {
      method: "PUT",
      body: JSON.stringify({ on, limit_usd: limit }),
    }),
  /** Fait écrire des questions par mon IA avant la partie. */
  writeInRoom: (code: string) => request<Room>(`/api/rooms/${code}/write`, { method: "POST" }),
  /** L'hôte commence la partie, une fois les questions prêtes. */
  beginRoom: (code: string) => request<Room>(`/api/rooms/${code}/begin`, { method: "POST" }),
  /** Prend la place de l'hôte absent. */
  hostRoom: (code: string) => request<Room>(`/api/rooms/${code}/host`, { method: "POST" }),
  /** Choisit une réponse, ou la valide définitivement. */
  answerRoom: (code: string, questionId: number, choice: number, validate: boolean) =>
    request<Room>(`/api/rooms/${code}/answers`, {
      method: "POST",
      body: JSON.stringify({ question_id: questionId, choice, validate_choice: validate }),
    }),
  nextInRoom: (code: string, number: number) =>
    request<Room>(`/api/rooms/${code}/next`, { method: "POST", body: JSON.stringify({ number }) }),
  listDecks: () => request<{ decks: DeckSummary[]; due: number }>("/api/cards"),
  getDeck: (courseId: number) => request<Deck>(`/api/courses/${courseId}/cards`),
  getCardSession: (courseId: number) =>
    request<{ cards: Flashcard[] }>(`/api/courses/${courseId}/cards/session`),
  /** L'IA écrit les cartes des leçons qui n'en ont pas encore (en arrière-plan). */
  generateCards: (courseId: number) =>
    request<Deck>(`/api/courses/${courseId}/cards/generate`, { method: "POST" }),
  addCard: (courseId: number, card: CardInput) =>
    request<Flashcard>(`/api/courses/${courseId}/cards`, { method: "POST", body: JSON.stringify(card) }),
  editCard: (id: number, card: CardInput) =>
    request<Flashcard>(`/api/cards/${id}`, { method: "PUT", body: JSON.stringify(card) }),
  deleteCard: (id: number) => request<void>(`/api/cards/${id}`, { method: "DELETE" }),
  reviewCard: (id: number, grade: CardGrade) =>
    request<CardReview>(`/api/cards/${id}/review`, { method: "POST", body: JSON.stringify({ grade }) }),
  listDocuments: () => request<DocumentInfo[]>("/api/documents"),
  listExercises: (courseId: number) => request<ExerciseSummary[]>(`/api/courses/${courseId}/exercises`),
  createExercise: (courseId: number, body: ExerciseInput) =>
    request<ExerciseDetail>(`/api/courses/${courseId}/exercises`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  getExercise: (id: number) => request<ExerciseDetail>(`/api/exercises/${id}`),
  updateExercise: (id: number, body: Partial<ExerciseInput>) =>
    request<ExerciseDetail>(`/api/exercises/${id}`, { method: "PATCH", body: JSON.stringify(body) }),
  deleteExercise: (id: number) => request<void>(`/api/exercises/${id}`, { method: "DELETE" }),
  uploadExerciseFile: (id: number, file: File, role: ExerciseFileRole) => {
    const form = new FormData();
    form.append("file", file);
    form.append("role", role);
    return request<ExerciseFile>(
      `/api/exercises/${id}/files`,
      { method: "POST", body: form, headers: {} },
      fetch,
      false,
    );
  },
  exerciseFileText: (id: number, fileId: number) =>
    request<{ filename: string; kind: string; text: string }>(`/api/exercises/${id}/files/${fileId}/text`),
  /** Adresse de téléchargement du fichier (toujours en pièce jointe). */
  exerciseFileUrl: (id: number, fileId: number) => `${API_URL}/api/exercises/${id}/files/${fileId}`,
  deleteExerciseFile: (id: number, fileId: number) =>
    request<void>(`/api/exercises/${id}/files/${fileId}`, { method: "DELETE" }),
  setExerciseStatus: (id: number, status: ExerciseStatus) =>
    request<ExerciseDetail>(`/api/exercises/${id}/status`, {
      method: "PUT",
      body: JSON.stringify({ status }),
    }),
  exerciseChat: (id: number, content: string, solve = false, ai: AIPick | null = null) =>
    request<ExerciseChatReply>(`/api/exercises/${id}/chat`, {
      method: "POST",
      body: JSON.stringify({ content, solve, ai }),
    }),
  clearExerciseChat: (id: number) => request<void>(`/api/exercises/${id}/messages`, { method: "DELETE" }),
  shareExercise: (id: number, email: string) =>
    request<ExerciseDetail>(`/api/exercises/${id}/shares`, {
      method: "POST",
      body: JSON.stringify({ email }),
    }),
  unshareExercise: (id: number, userId: number) =>
    request<ExerciseDetail>(`/api/exercises/${id}/shares/${userId}`, { method: "DELETE" }),
  sharedWork: (id: number, ownerId: number) => request<SharedWork>(`/api/exercises/${id}/shared/${ownerId}`),
  uploadDocument: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    // Pas de Content-Type JSON : le navigateur pose lui-même l'en-tête multipart.
    return request<DocumentInfo>("/api/documents", { method: "POST", body: form, headers: {} }, fetch, false);
  },
  /** Lit une page web (https) et l'enregistre comme document. */
  importUrl: (url: string) =>
    request<DocumentInfo>("/api/documents/url", { method: "POST", body: JSON.stringify({ url }) }),
  deleteDocument: (id: number) => request<void>(`/api/documents/${id}`, { method: "DELETE" }),
  chat: (
    messages: ChatMessage[],
    context: { lessonId?: number; courseId?: number },
    ai: AIPick | null = null,
  ) =>
    request<ChatReply>("/api/chat", {
      method: "POST",
      body: JSON.stringify({ messages, lesson_id: context.lessonId, course_id: context.courseId, ai }),
    }),
  getSettings: () => request<AppSettings>("/api/settings"),
  updateAIOptions: (input: AIOptionsInput) =>
    request<AppSettings>("/api/settings/options", { method: "PUT", body: JSON.stringify(input) }),
  updateFallbacks: (input: FallbacksInput) =>
    request<AppSettings>("/api/settings/fallbacks", { method: "PUT", body: JSON.stringify(input) }),
  createConnection: (kind: string, input: ConnectionInput) =>
    request<AppSettings>("/api/settings/connections", {
      method: "POST",
      body: JSON.stringify({ kind, ...input }),
    }),
  saveConnection: (id: number, input: ConnectionInput) =>
    request<AppSettings>(`/api/settings/connections/${id}`, {
      method: "PUT",
      body: JSON.stringify(input),
    }),
  deleteConnection: (id: number) =>
    request<AppSettings>(`/api/settings/connections/${id}`, { method: "DELETE" }),
  /** `model` : tester un autre modèle avec la même clé. */
  connectionModels: (id: number, refresh = false) =>
    request<ProviderModels>(`/api/settings/connections/${id}/models${refresh ? "?refresh=true" : ""}`),
  testConnection: (id: number, model?: string) =>
    request<ConnectionTest>(
      `/api/settings/connections/${id}/test${model ? `?model=${encodeURIComponent(model)}` : ""}`,
      { method: "POST" },
    ),
  getShares: () => request<AIShares>("/api/settings/shares"),
  createShare: (input: { connection_id: number; username: string; limit_usd: number } & ModelRule) =>
    request<AIShares>("/api/settings/shares", { method: "POST", body: JSON.stringify(input) }),
  /** Sans règle : modèles permis inchangés. */
  changeShare: (id: number, input: { limit_usd: number; paused: boolean } & Partial<ModelRule>) =>
    request<AIShares>(`/api/settings/shares/${id}`, { method: "PUT", body: JSON.stringify(input) }),
  acceptShare: (id: number) => request<AIShares>(`/api/settings/shares/${id}/accept`, { method: "POST" }),
  /** Arrêter (propriétaire), refuser ou ne plus utiliser (invité). */
  stopShare: (id: number) => request<AIShares>(`/api/settings/shares/${id}`, { method: "DELETE" }),
  /** Auteurs d'un cours à plusieurs : à qui le tour, ce que chacun a écrit et dépensé. */
  getAuthors: (id: number) => request<Authors>(`/api/courses/${id}/authors`),
  /** `limitUsd` : limite de l'IA du créateur, prise à la première invitation. */
  inviteAuthor: (id: number, username: string, limitUsd: number | null = null) =>
    request<Authors>(`/api/courses/${id}/authors`, {
      method: "POST",
      body: JSON.stringify({ username, limit_usd: limitUsd }),
    }),
  lendMyAI: (id: number, lends: boolean, limitUsd: number | null) =>
    request<Authors>(`/api/courses/${id}/authors/me`, {
      method: "PUT",
      body: JSON.stringify({ lends, limit_usd: limitUsd }),
    }),
  removeAuthor: (id: number, authorId: number) =>
    request<void>(`/api/courses/${id}/authors/${authorId}`, { method: "DELETE" }),
  /** Fait écrire mes prochaines leçons par mon IA, en arrière-plan. */
  writeAhead: (id: number, count: number) =>
    request<Course>(`/api/courses/${id}/authors/ahead`, { method: "POST", body: JSON.stringify({ count }) }),
  getAuthorInvitations: () => request<AuthorInvitation[]>("/api/author-invitations"),
  acceptAuthorInvitation: (courseId: number, lends: boolean, limitUsd: number | null) =>
    request<Course>(`/api/author-invitations/${courseId}/accept`, {
      method: "POST",
      body: JSON.stringify({ lends, limit_usd: limitUsd }),
    }),
  declineAuthorInvitation: (courseId: number) =>
    request<void>(`/api/author-invitations/${courseId}/decline`, { method: "POST" }),
  getSharing: (id: number) => request<Sharing>(`/api/courses/${id}/sharing`),
  enableLink: (id: number) => request<Sharing>(`/api/courses/${id}/sharing/link`, { method: "POST" }),
  disableLink: (id: number) => request<Sharing>(`/api/courses/${id}/sharing/link`, { method: "DELETE" }),
  shareWithAccount: (id: number, email: string) =>
    request<Sharing>(`/api/courses/${id}/sharing/accounts`, {
      method: "POST",
      body: JSON.stringify({ email }),
    }),
  removeReader: (id: number, readerId: number) =>
    request<Sharing>(`/api/courses/${id}/sharing/readers/${readerId}`, { method: "DELETE" }),
  publish: (id: number) => request<Course>(`/api/courses/${id}/publish`, { method: "POST" }),
  unpublish: (id: number) => request<Course>(`/api/courses/${id}/publish`, { method: "DELETE" }),
  /** Ouvre un lien de partage : un parcours rejoint « Mes cours » ; un cours est proposé (offer). */
  openShared: (token: string) =>
    request<{ course: Course | null; offer: Offer | null }>(`/api/shared/${encodeURIComponent(token)}`, {
      method: "POST",
    }),
  listOffers: () => request<Offer[]>("/api/offers"),
  acceptOffer: (id: number) => request<Course>(`/api/offers/${id}/accept`, { method: "POST" }),
  declineOffer: (id: number) => request<void>(`/api/offers/${id}/decline`, { method: "POST" }),
  reshare: (id: number) =>
    request<{ receivers: number }>(`/api/courses/${id}/sharing/reshare`, { method: "POST" }),
  setCourseDocuments: (id: number, documentIds: number[]) =>
    request<Course>(`/api/courses/${id}/documents`, {
      method: "PUT",
      body: JSON.stringify({ document_ids: documentIds }),
    }),
  follow: (id: number) => request<Course>(`/api/courses/${id}/follow`, { method: "POST" }),
  unfollow: (id: number) => request<void>(`/api/courses/${id}/follow`, { method: "DELETE" }),
  catalog: (q = "", level: Level | "" = "") => {
    const params = new URLSearchParams();
    if (q) params.set("q", q);
    if (level) params.set("level", level);
    return request<CourseSummary[]>(`/api/catalog?${params}`);
  },
  reportCourse: (id: number, reason: string) =>
    request<void>(`/api/courses/${id}/report`, { method: "POST", body: JSON.stringify({ reason }) }),
  adminAccounts: () => request<AdminAccount[]>("/api/admin/accounts"),
  adminUpdateAccount: (id: number, change: AccountChange) =>
    request<AdminAccount[]>(`/api/admin/accounts/${id}`, { method: "PUT", body: JSON.stringify(change) }),
  adminPasswordLink: (id: number) =>
    request<{ token: string; hours: number }>(`/api/admin/accounts/${id}/password-link`, { method: "POST" }),
  adminDeleteAccount: (id: number, confirm: string, keepPublic: boolean) =>
    request<void>(`/api/admin/accounts/${id}/delete`, {
      method: "POST",
      body: JSON.stringify({ confirm, keep_public: keepPublic }),
    }),
  adminCourses: () => request<AdminSharedCourse[]>("/api/admin/courses"),
  adminRemoveCourse: (id: number, reason: string) =>
    request<void>(`/api/admin/courses/${id}/remove`, { method: "POST", body: JSON.stringify({ reason }) }),
  adminAllowCourse: (id: number) => request<void>(`/api/admin/courses/${id}/allow`, { method: "POST" }),
  adminDismissCourse: (id: number) => request<void>(`/api/admin/courses/${id}/dismiss`, { method: "POST" }),
  adminReports: () => request<AdminReports>("/api/admin/reports"),
  adminSettleQuestion: (id: number, keep: boolean) =>
    request<void>(`/api/admin/questions/${id}`, { method: "POST", body: JSON.stringify({ keep }) }),
  adminSubjects: () => request<AdminSubjects>("/api/admin/subjects"),
  adminUpdateSubject: (body: {
    key: string;
    name?: string;
    theme?: string;
    parent_key?: string;
    personal?: boolean;
  }) => request<AdminSubjects>("/api/admin/subjects", { method: "PUT", body: JSON.stringify(body) }),
  adminDetachSubject: (key: string) =>
    request<AdminSubjects>("/api/admin/subjects/detach", { method: "POST", body: JSON.stringify({ key }) }),
  adminUndoMove: (id: number) =>
    request<AdminSubjects>(`/api/admin/subjects/moves/${id}/undo`, { method: "POST" }),
  adminStartReview: () => request<AdminReview>("/api/admin/subjects/review", { method: "POST" }),
  adminAcceptReview: (numbers: number[]) =>
    request<AdminSubjects>("/api/admin/subjects/review/accept", {
      method: "POST",
      body: JSON.stringify({ numbers }),
    }),
  adminStartDoubles: () => request<AdminDoubles>("/api/admin/question-doubles", { method: "POST" }),
  adminPairs: (offset: number) =>
    request<{ total: number; groups: AdminPairGroup[] }>(`/api/admin/question-pairs?offset=${offset}`),
  /** `ids` null : toutes les paires qui attendent. `questionId` : seulement celles de cette question. */
  adminSettlePairs: (ids: number[] | null, decision: PairDecision, questionId?: number) =>
    request<void>("/api/admin/question-pairs", {
      method: "POST",
      body: JSON.stringify({ ids, decision, question_id: questionId ?? null }),
    }),
  adminSetDoublesAuto: (confidence: number | null) =>
    request<AdminSubjects>("/api/admin/question-pairs/auto", {
      method: "PUT",
      body: JSON.stringify({ confidence }),
    }),
  adminDeleteQuestions: (ids: number[]) =>
    request<void>("/api/admin/question-deletions", { method: "POST", body: JSON.stringify({ ids }) }),
  adminStartTagging: () => request<AdminTagging>("/api/admin/question-tags", { method: "POST" }),
  adminQuestions: (where: {
    theme?: string;
    subject?: string;
    q: string;
    offset: number;
    hidden: boolean;
  }) => {
    const params = new URLSearchParams({
      q: where.q,
      offset: String(where.offset),
      hidden: String(where.hidden),
    });
    if (where.theme) params.set("theme", where.theme);
    if (where.subject) params.set("subject", where.subject);
    return request<AdminBankPage>(`/api/admin/questions?${params}`);
  },
  adminSite: () => request<AdminSite>("/api/admin/site"),
  adminLoginServices: () => request<AdminLoginService[]>("/api/admin/login-providers"),
  /** `secret` absent : garde celui déjà enregistré. */
  adminSaveLoginService: (kind: ServiceKind, access: { client_id: string; secret?: string }) =>
    request<AdminLoginService[]>(`/api/admin/login-providers/${kind}`, {
      method: "PUT",
      body: JSON.stringify(access),
    }),
  adminRemoveLoginService: (kind: ServiceKind) =>
    request<AdminLoginService[]>(`/api/admin/login-providers/${kind}`, { method: "DELETE" }),
  adminSetSite: (changes: Partial<Pick<AdminSite, "registration_open" | "allow_weak_passwords">>) =>
    request<AdminSite>("/api/admin/site", { method: "PUT", body: JSON.stringify(changes) }),
  similar: (topic: string) =>
    request<{ course: CourseSummary; score: number }[]>(
      `/api/catalog/similar?${new URLSearchParams({ topic })}`,
    ),
  getProfile: () => request<Profile>("/api/profile"),
  addNote: (kind: "preference" | "skill" | "difficulty", text: string, domain?: string) =>
    request<MemoryNote>("/api/profile/notes", {
      method: "POST",
      body: JSON.stringify({ kind, text, domain: domain || null }),
    }),
  deleteNote: (id: number) => request<void>(`/api/profile/notes/${id}`, { method: "DELETE" }),
  /** Mémoire commune à tous les comptes (administrateur seulement). */
  globalMemory: () => request<MemoryNote[]>("/api/memory/global"),
  cloud: () => request<CloudOverview>("/api/cloud"),
  startCloudJob: (body: { script: string; minutes: number; packages: string[]; gpu_flavor?: string }) =>
    request<CloudJob>("/api/cloud/jobs", { method: "POST", body: JSON.stringify(body) }),
  startGpuSession: (body: { connection_id: number; hours: number }) =>
    request<CloudJob>("/api/cloud/gpu", { method: "POST", body: JSON.stringify(body) }),
  gpuPlan: (model: string, flavor: string) =>
    request<GpuPlan>(`/api/cloud/gpu/plan?${new URLSearchParams({ model, flavor })}`),
  cloudProposals: () => request<CloudJob[]>("/api/cloud/proposals"),
  approveCloudJob: (id: number) => request<CloudJob>(`/api/cloud/jobs/${id}/approve`, { method: "POST" }),
  rejectCloudJob: (id: number) => request<CloudJob>(`/api/cloud/jobs/${id}/reject`, { method: "POST" }),
  saveCloudPreferences: (body: { gpu_flavors: string[]; auto_approve: boolean; auto_max_eur: number }) =>
    request<CloudOverview>("/api/cloud/preferences", { method: "PUT", body: JSON.stringify(body) }),
  stopCloudJob: (id: number) => request<CloudJob>(`/api/cloud/jobs/${id}/stop`, { method: "POST" }),
  deleteGlobalNote: (id: number) => request<void>(`/api/memory/global/${id}`, { method: "DELETE" }),
  /** Envoie une suggestion ; l'IA la relit en arrière-plan (suivre `status`). */
  suggest: ({ kind, text, lessonId, courseId }: SuggestionInput) =>
    request<Suggestion>("/api/suggestions", {
      method: "POST",
      body: JSON.stringify({ kind, text, lesson_id: lessonId ?? null, course_id: courseId ?? null }),
    }),
  listSuggestions: (lessonId?: number) =>
    request<Suggestion[]>(`/api/suggestions${lessonId ? `?lesson_id=${lessonId}` : ""}`),
  retrySuggestion: (id: number) => request<Suggestion>(`/api/suggestions/${id}/review`, { method: "POST" }),
  /** Met à jour la leçon d'après une suggestion déjà acceptée, en arrière-plan. */
  applySuggestion: (id: number) => request<Suggestion>(`/api/suggestions/${id}/apply`, { method: "POST" }),
  deleteSuggestion: (id: number) => request<void>(`/api/suggestions/${id}`, { method: "DELETE" }),
  /** Lance la réécriture de la leçon pour ce compte, en arrière-plan. */
  adaptLesson: (id: number, wish = "") =>
    request<Adaptation>(`/api/lessons/${id}/adapt`, {
      method: "POST",
      body: JSON.stringify({ request: wish }),
    }),
  removeAdaptation: (id: number) => request<void>(`/api/lessons/${id}/adapt`, { method: "DELETE" }),
  /** Discussion globale, ou celle d'un cours (séparée) avec `courseId`. */
  assistantHistory: (courseId?: number) =>
    request<AssistantMessage[]>(`/api/assistant${courseId ? `?course_id=${courseId}` : ""}`),
  askAssistant: (content: string, ai: AIPick | null = null) =>
    request<AssistantReply>("/api/assistant", { method: "POST", body: JSON.stringify({ content, ai }) }),
  clearAssistant: (courseId?: number) =>
    request<void>(`/api/assistant${courseId ? `?course_id=${courseId}` : ""}`, { method: "DELETE" }),
  /** Coûts des IA du compte, sur les `days` derniers jours (tout l'historique sans). */
  costs: (days?: number) => request<CostSummary>(`/api/usage${days ? `?days=${days}` : ""}`),
  /** Coût probable d'un cours avant sa création, avec les IA du compte. */
  estimateCourse: ({
    format = "parcours",
    level,
    levelEnd,
    generateAll = false,
    usePapers = false,
  }: Pick<CourseInput, "format" | "generateAll" | "usePapers"> & { level: Level; levelEnd: Level }) =>
    request<CostEstimate>("/api/usage/estimate", {
      method: "POST",
      body: JSON.stringify({
        format,
        level,
        level_end: levelEnd,
        generate_all: generateAll,
        use_papers: usePapers,
      }),
    }),
  prices: () => request<ModelPrices>("/api/usage/prices"),
  savePrice: (price: ModelPrice) =>
    request<ModelPrices>("/api/usage/prices", { method: "PUT", body: JSON.stringify(price) }),
  deletePrice: (model: string) =>
    request<ModelPrices>(`/api/usage/prices?${new URLSearchParams({ model })}`, { method: "DELETE" }),
  me: () => request<User>("/api/auth/me"),
  authOptions: () => request<AuthOptions>("/api/auth/options"),
  login: (email: string, password: string) =>
    request<User>("/api/auth/login", { method: "POST", body: JSON.stringify({ email, password }) }),
  register: (email: string, password: string, username: string) =>
    request<User>("/api/auth/register", {
      method: "POST",
      body: JSON.stringify({ email, password, username }),
    }),
  setUsername: (username: string) =>
    request<User>("/api/auth/username", { method: "PUT", body: JSON.stringify({ username }) }),
  /** Nouveau mot de passe avec le lien donné par l'administrateur. */
  resetPassword: (token: string, password: string) =>
    request<void>("/api/auth/reset", { method: "POST", body: JSON.stringify({ token, password }) }),
  /** Adresse du service (Google…) où envoyer le navigateur. `link` : relier au compte connecté. */
  startService: (kind: ServiceKind, next: string, link = false) =>
    request<{ url: string }>(`/api/auth/external/${kind}/start`, {
      method: "POST",
      body: JSON.stringify({ next, link }),
    }),
  linkedServices: () => request<LinkedService[]>("/api/auth/external"),
  unlinkService: (kind: ServiceKind) => request<void>(`/api/auth/external/${kind}`, { method: "DELETE" }),
  /** Service reconnu, en attente d'être relié au compte qui a le même e-mail. */
  pendingLink: () => request<PendingLink>("/api/auth/external/pending"),
  attachService: () => request<void>("/api/auth/external/attach", { method: "POST" }),
  /** Ferme aussi les autres sessions du compte et l'accès des apps d'IA. */
  changePassword: (current: string, password: string) =>
    request<void>("/api/auth/password", {
      method: "PUT",
      body: JSON.stringify({ current_password: current, password }),
    }),
  logout: () => request<void>("/api/auth/logout", { method: "POST" }),
};

export { request as _requestForTests };

type HealthOptions = {
  baseUrl?: string;
  fetchImpl?: typeof fetch;
  signal?: AbortSignal;
  timeoutMs?: number;
};

/** Interroge /api/health. Renvoie null si l'API ne répond pas (erreur, HTTP != 2xx, délai dépassé). */
export async function fetchHealth({
  baseUrl = API_URL,
  fetchImpl = fetch,
  signal,
  timeoutMs = 5000,
}: HealthOptions = {}): Promise<Health | null> {
  const timeout = AbortSignal.timeout(timeoutMs);
  const combined = signal ? AbortSignal.any([signal, timeout]) : timeout;
  try {
    const response = await fetchImpl(`${baseUrl}/api/health`, {
      cache: "no-store",
      signal: combined,
    });
    if (!response.ok) return null;
    return (await response.json()) as Health;
  } catch {
    return null;
  }
}

/** Paramètres de la demande d'idées : d'autres idées, et le domaine de la carte s'il y en a un. */
export function ideasQuery(refresh: boolean, place: IdeasPlace | null): string {
  const params = new URLSearchParams();
  if (refresh) params.set("refresh", "true");
  if (place) {
    params.set("domain", place.domain);
    if (place.discipline) params.set("discipline", place.discipline);
  }
  const text = params.toString();
  return text ? `?${text}` : "";
}

/** Adresse complète d'un lien de partage, sur ce site. */
export function shareUrl(token: string, origin: string): string {
  return `${origin}/partage/${encodeURIComponent(token)}`;
}
