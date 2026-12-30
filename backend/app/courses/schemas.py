"""Schémas d'entrée / sortie de l'API des cours."""

from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, model_validator

from app.ai.options import CourseAIOptions
from app.courses.regenerate import Keep
from app.learning.rules import Difficulty
from app.learning.schemas import AnswerIn, NotionState, Reward
from app.profile.schemas import AdaptationOut

Level = Literal["debutant", "intermediaire", "avance", "expert"]
LEVEL_ORDER: list[str] = ["debutant", "intermediaire", "avance", "expert"]
LessonKind = Literal["lesson", "test", "exam", "recap"]
ModuleKind = Literal["module", "recap", "exam"]
# todo : chapitre « pour aller plus loin » pas encore préparé (à la demande de l'élève).
LevelStatus = Literal["planning", "ready", "failed", "todo"]
# Mini-niveau d'un chapitre (cours en chapitres) ou partie « pour aller plus loin ».
LevelPart = Literal["bases", "coeur", "approfondi", "plus_loin"]
# waiting : le plan s'écrit depuis l'app Claude de l'auteur (voir app/claude_app).
CourseStatus = Literal["planning", "ready", "failed", "waiting"]
# owner : créateur ; author : co-auteur (COA-01) ; reader : suit le cours (partagé, lien,
# catalogue) ; visitor : cours public
# ouvert sans le suivre.
Role = Literal["owner", "author", "reader", "visitor"]
Visibility = Literal["private", "public"]
# « parcours » : de débutant à expert en niveaux séparés ; « cours » : un seul niveau (choisi
# par l'élève ou par l'IA), en chapitres comme un cours classique, pour travailler un cours ou
# réviser un examen : chaque chapitre a l'essentiel puis des détails facultatifs. Complétable
# par de nouveaux chapitres.
CourseFormat = Literal["parcours", "cours"]


def _legacy_format(value: object) -> object:
    """L'ancienne forme « revision » (révision d'examen) est devenue « cours » : les anciens
    clients (app mobile) l'envoient encore."""
    return "cours" if value == "revision" else value


CourseFormatIn = Annotated[CourseFormat, BeforeValidator(_legacy_format)]
# Façons dont un niveau (ou un chapitre) est validé.
ValidatedBy = Literal["exam", "recap", "essentiel"]


class CourseCreate(BaseModel):
    topic: str = Field(min_length=2, max_length=300)
    format: CourseFormatIn = "parcours"
    # Ignorés (anciens clients) : un parcours va toujours des bases à l'expert, et l'IA choisit
    # le niveau d'un cours. Voir `service.level_bounds`.
    level: Level = "debutant"
    level_end: Level | None = None
    # Cours en chapitres : toujours vrai (l'IA choisit le niveau, `level` est ignoré).
    level_auto: bool = False
    document_ids: list[int] = []
    # Générer tout le cours (leçons, tests, examen) en arrière-plan, sans attendre l'élève.
    generate_all: bool = False
    # S'appuyer sur de vrais papiers scientifiques (résumés), cités dans les leçons.
    use_papers: bool = False
    # Résumé de la discussion de cadrage (modifiable par l'élève), transmis au plan et aux leçons.
    brief: str | None = Field(default=None, max_length=3000)
    # Paramètres avancés : IA et modèles par rôle, plage de l'IA économique, relecture…
    # (absent : réglages du compte).
    ai_options: CourseAIOptions | None = None

    @model_validator(mode="before")
    @classmethod
    def _legacy_revision(cls, data: Any) -> Any:
        # L'ancienne « révision d'examen » laissait toujours l'IA choisir le niveau.
        if isinstance(data, dict) and data.get("format") == "revision":
            return {**data, "level_auto": data.get("level_auto", True)}
        return data

    @model_validator(mode="after")
    def _check_range(self) -> "CourseCreate":
        if self.level_end is not None and LEVEL_ORDER.index(self.level_end) < LEVEL_ORDER.index(
            self.level
        ):
            raise ValueError("le niveau d'arrivée doit être au moins le niveau de départ")
        if self.format != "cours":
            self.level_auto = False
        else:
            # Un cours n'a pas de niveau à choisir : l'IA le déduit du sujet et des documents,
            # et l'assistant s'adapte à l'élève pendant la révision. Rien n'est écrit à
            # l'avance (le niveau et « tout générer » envoyés par un ancien client sont
            # ignorés).
            self.level_auto, self.generate_all = True, False
            self.level, self.level_end = "intermediaire", None
        if self.format == "cours" and self.level_end not in (None, self.level):
            raise ValueError("un cours en chapitres a un seul niveau (level_end = level)")
        return self


class CourseUnlockIn(BaseModel):
    """Cours en chapitres : lever (ou remettre) l'ordre imposé, pour ce compte."""

    unlocked: bool


class CourseReorient(BaseModel):
    """Régénérer un cours (CAD-03, CAD-06) : au moins une raison parmi de nouvelles attentes, les
    nouveautés de Cursus et des sources qui ont changé."""

    # Attentes après la discussion ; vide : celles du cours ne changent pas.
    brief: str = Field(default="", max_length=3000)
    keep: Keep = "parts"
    # Profiter de ce que Cursus sait faire maintenant (chemins, exercices plus variés…).
    modernize: bool = False
    # Nouvelle liste des documents du cours (None : ne change pas).
    document_ids: list[int] | None = Field(default=None, max_length=50)
    # Ignorés, comme à la création (`service.level_bounds`).
    level: Level = "debutant"
    level_end: Level | None = None
    # Cours en chapitres : l'IA choisit le niveau (None : ne change pas).
    level_auto: bool | None = None
    # Générer tout le nouveau cours en arrière-plan.
    generate_all: bool = False

    @model_validator(mode="after")
    def _check_range(self) -> "CourseReorient":
        if not self.brief.strip() and not self.modernize and self.document_ids is None:
            raise ValueError("dis ce qui doit changer")
        if self.level_end is not None and LEVEL_ORDER.index(self.level_end) < LEVEL_ORDER.index(
            self.level
        ):
            raise ValueError("le niveau d'arrivée doit être au moins le niveau de départ")
        return self


class DocumentRef(BaseModel):
    id: int
    filename: str


class PaperOut(BaseModel):
    """Papier réel (Semantic Scholar ou arXiv)."""

    id: int | None
    source: str
    title: str
    authors: list[str]
    year: int | None
    abstract: str
    url: str
    pdf_url: str | None
    venue: str | None
    citations: int | None
    is_review: bool


class LessonPaperOut(PaperOut):
    reason: str
    cited: bool


class Source(BaseModel):
    document_id: int
    filename: str
    page: int | None
    excerpt: str
    url: str | None = None  # page web d'origine


class SourceLesson(BaseModel):
    id: int
    title: str


class CourseSourceOut(BaseModel):
    """Source du cours (papier, document importé ou page web), classée."""

    key: str
    kind: Literal["paper", "document", "web"]
    title: str
    url: str | None
    # Papier réel (Semantic Scholar ou arXiv) ; None pour un document.
    paper: PaperOut | None
    # « essentielle », « pepite » (intéressante même si moins importante) ou « autre ».
    tier: Literal["essentielle", "pepite", "autre"]
    # Pourquoi la lire, d'après le classement de l'IA.
    note: str | None
    # Le cours entier s'appuie dessus (papiers du cours, documents importés).
    base: bool
    cited_in: list[SourceLesson]
    suggested_in: list[SourceLesson]
    # Raisons données quand elle a été proposée en lecture dans une leçon.
    reasons: list[str]


class CourseSourcesOut(BaseModel):
    sources: list[CourseSourceOut]
    # Classement fait par l'IA (sinon : par nombre de leçons qui s'en servent).
    ranked_by: str | None
    ranked_at: datetime | None


class LessonSummary(BaseModel):
    id: int
    kind: LessonKind
    title: str
    summary: str
    generated: bool
    generating: bool
    generation_error: str | None
    # Pas écrite parce qu'un auteur a arrêté la génération (pas une panne).
    stopped: bool = False
    completed: bool
    # Étape fermée tant qu'on n'y est pas arrivé (voir courses.service.lock_reason).
    locked: bool
    # Pourquoi elle est fermée, en une phrase (None : ouverte).
    lock_reason: str | None = None
    score_correct: int | None
    score_total: int | None
    # Tests et examen : réussi à partir de 70 % de bonnes réponses (None : pas encore fait).
    passed: bool | None
    # Mise à jour importante depuis que ce compte l'a faite : il peut la refaire.
    updated: bool = False
    # Notions de l'étape travaillées (leçon) ou vérifiées (test).
    notions: list[str] = []


class ModuleOut(BaseModel):
    id: int
    kind: ModuleKind
    # Branche du chemin (None : tronc commun).
    branch: str | None = None
    # facile, moyen ou difficile : multiplie les XP (examen : difficile).
    difficulty: Difficulty = "moyen"
    # Cours en chapitres : « détails » du chapitre (facultatifs, jamais bloquants).
    detail: bool = False
    title: str
    level: Level | None
    objectives: list[str]
    lessons: list[LessonSummary]


class CourseSummary(BaseModel):
    id: int
    role: Role
    visibility: Visibility
    title: str
    topic: str
    format: CourseFormat = "parcours"
    level: Level
    level_end: Level
    # Cours en chapitres dont l'IA choisit le niveau.
    level_auto: bool = False
    description: str
    # Carte du savoir (None : pas encore classé).
    domain: str | None = None
    discipline: str | None = None
    created_at: datetime
    status: CourseStatus
    error: str | None
    # Cours écrit depuis l'app Claude de l'auteur, pas par les IA de Réglages.
    claude_app: bool = False
    full_generation: bool
    use_papers: bool
    # Génération complète en cours (en arrière-plan).
    generating: bool
    lessons_total: int
    lessons_generated: int
    lessons_completed: int
    # Niveaux à suivre : tout le cours, ou le tronc commun et les chemins commencés d'un
    # parcours qui se sépare (le premier chemin tant qu'aucun n'est commencé).
    levels_total: int
    levels_validated: int
    # Étapes de ces niveaux (`lessons_*` compte tout le cours, chemins non suivis compris).
    steps_total: int
    steps_completed: int
    next_lesson_id: int | None
    # Parcours qui se sépare : ses routes complètes (noms des chemins pris à chaque
    # séparation), le chemin où en est ce compte (vide : aucun commencé), et si c'est le
    # moment d'en choisir un (tout est validé jusqu'à une séparation).
    paths: list[list[str]] = []
    chosen_path: list[str] = []
    path_choice: bool = False
    # Cours en chapitres : ce compte a levé l'ordre imposé (toutes les étapes ouvertes).
    unlocked: bool = False


class LevelOut(BaseModel):
    """Niveau (étape) du cours : une partie complète, avec son résumé express et son examen."""

    id: int
    position: int
    level: Level
    # Cours en chapitres : mini-niveau ou « plus_loin » ; None pour un parcours.
    part: LevelPart | None = None
    # Chemin du niveau dans un parcours qui se sépare : noms pris à chaque séparation (vide :
    # tronc commun).
    path: list[str] = []
    title: str
    description: str
    notions: list[str]
    status: LevelStatus
    error: str | None
    generating: bool
    lessons_total: int
    lessons_generated: int
    lessons_completed: int
    # Validé par l'examen du niveau ou par le résumé express, réussis (≥ 70 %) ; révision
    # d'examen : aussi par l'essentiel du chapitre franchi (ses tests réussis).
    validated: bool
    validated_by: ValidatedBy | None
    recap_lesson_id: int | None
    exam_lesson_id: int | None
    next_lesson_id: int | None
    # Maîtrise de chaque notion du niveau pour ce compte.
    mastery: list[NotionState] = []
    # Cours régénéré : ce compte avait déjà fait presque la même chose dans l'ancienne version ;
    # le résumé express puis l'examen suffisent (simple indication).
    already_seen: bool = False
    # Branche commencée par ce compte (None : aucune, ou niveau sans branche).
    chosen_branch: str | None = None
    # Dans l'ordre : résumé express, modules, examen du niveau.
    modules: list[ModuleOut]


class CourseOut(CourseSummary):
    provider: str
    documents: list[DocumentRef]
    brief: str | None
    # Papiers sur lesquels s'appuie le cours, numérotés [P1]… dans les leçons.
    papers: list[PaperOut]
    levels: list[LevelOut]
    # Auteur seulement : étapes qu'il doit encore faire avant de pouvoir publier (None pour
    # les autres comptes).
    author_steps_left: int | None = None
    # Auteur seulement : pourquoi l'administrateur a retiré le cours du partage.
    removed_reason: str | None = None
    # Auteurs seulement : une génération vient d'être arrêtée ; ce qui a été coupé ou gardé.
    stopped: str | None = None


class LessonOut(BaseModel):
    id: int
    # Rôle du compte sur le cours : seuls les auteurs (owner, author) font écrire ou régénérer.
    role: Role
    course_id: int
    course_title: str
    level_id: int
    level_title: str
    level: Level
    module_title: str
    kind: LessonKind
    title: str
    summary: str
    # None tant que la leçon n'est pas générée, ou tant que l'étape est fermée.
    blocks: list[dict[str, Any]] | None
    generating: bool
    # Écrite depuis l'app Claude de l'auteur : l'ouvrir ne lance pas son écriture.
    claude_app: bool = False
    # Une suggestion acceptée modifie la leçon en ce moment (elle reste lisible).
    updating: bool = False
    generation_error: str | None
    # Pas écrite parce qu'un auteur a arrêté la génération (pas une panne).
    stopped: bool = False
    locked: bool
    lock_reason: str | None = None
    sources: list[Source]
    # IA qui a écrit la leçon (« Gemini · gemini-3.5-flash »).
    generated_by: str | None
    # Cours à plusieurs auteurs : pseudo de celui dont l'IA a écrit la leçon.
    written_by: str | None = None
    # Relecture par l'IA de revue (voir app/courses/review.py) : auteur seulement.
    review: dict[str, Any] | None
    reviewed_by: str | None
    review_error: str | None
    # Réécritures faites par l'IA qui a écrit la leçon, après relecture.
    review_rewrites: int = 0
    reviewing: bool
    # Lectures : papiers cités dans la leçon, puis « pour aller plus loin ».
    papers: list[LessonPaperOut]
    # Mise à jour importante depuis que ce compte l'a faite (ses scores sont gardés).
    updated: bool = False
    completed: bool
    score_correct: int | None
    score_total: int | None
    passed: bool | None
    previous_lesson_id: int | None
    # Test de section : sa première leçon (pour refaire la section après un échec).
    section_first_lesson_id: int | None = None
    next_lesson_id: int | None
    # Dernière étape avant une séparation : la suite est un chemin à choisir (page du cours).
    choose_path: bool = False
    # Version réécrite pour ce compte (« Adapter pour moi »), None s'il n'en a pas.
    adaptation: AdaptationOut | None = None
    notions: list[str] = []
    # Étapes du module de la leçon, dans l'ordre : avancement affiché en haut de la leçon.
    module_steps: list[LessonSummary] = []
    # Récompenses de l'étape qui vient d'être enregistrée (réponse de /progress seulement).
    reward: Reward | None = None


class ProgressIn(BaseModel):
    correct: int = Field(ge=0)
    total: int = Field(ge=0)
    # Résultat de chaque exercice (carnet d'erreurs) ; vide pour un ancien client.
    answers: list[AnswerIn] = Field(default_factory=list, max_length=200)
    # Exercices de la version adaptée au compte (sinon : version d'origine).
    adapted: bool = False


class ReaderOut(BaseModel):
    id: int
    # E-mail seulement pour les comptes ajoutés par l'auteur (il le connaît déjà).
    email: str | None
    via: Literal["account", "link", "public"]
    # Cours en chapitres (partagé par copie) : où en est le dernier partage avec ce compte.
    state: Literal["pending", "accepted", "declined"] | None = None


class SharingOut(BaseModel):
    link_token: str | None
    visibility: Visibility
    readers: list[ReaderOut]
    # Cours en chapitres : partagé par copie (le receveur accepte, puis a la sienne).
    by_copy: bool = False


class OfferOut(BaseModel):
    """Cours en chapitres partagé avec le compte, en attente de son accord."""

    id: int
    via: Literal["account", "link"]
    title: str
    description: str
    # E-mail de l'auteur seulement s'il a partagé avec ce compte (pas pour un lien transmis).
    author_email: str | None
    chapters: int
    documents: int
    # Le compte a déjà sa copie : accepter met à jour ses documents (added, removed).
    copy_id: int | None
    added: list[str]
    removed: list[str]
    # Chapitres ajoutés par l'auteur, que la copie n'a pas encore (« Grand › Petit »).
    new_chapters: list[str] = []
    created_at: datetime


class SharedOut(BaseModel):
    """Lien de partage ouvert : le cours suivi (parcours) ou l'offre à accepter (cours)."""

    course: CourseOut | None = None
    offer: OfferOut | None = None


class ReportIn(BaseModel):
    """Signalement d'un cours du catalogue."""

    model_config = ConfigDict(str_strip_whitespace=True)

    reason: str = Field(min_length=3, max_length=500)


class ReshareOut(BaseModel):
    receivers: int


class CourseDocumentsIn(BaseModel):
    document_ids: list[int] = Field(max_length=50)


class ShareAccountIn(BaseModel):
    email: str = Field(min_length=3, max_length=320)


class SimilarCourse(BaseModel):
    course: CourseSummary
    score: float
