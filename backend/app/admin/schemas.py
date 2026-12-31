"""Données de l'espace d'administration. Rien de privé n'y passe : ni leçon, ni discussion, ni
clé d'IA ; d'un cours, seulement son titre, et seulement s'il est partagé."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.auth.external import Kind


class AccountOut(BaseModel):
    id: int
    email: str
    username: str | None
    is_admin: bool
    sharing_blocked: bool
    suspended: bool
    quiz_editor: bool
    created_at: datetime
    last_seen_at: datetime | None
    courses: int
    # Cours publics, partagés par lien ou avec des comptes.
    shared: int
    # Comptes différents qui suivent ses cours, et ceux de ses cours qui sont au catalogue.
    followers: int
    public: int


class AccountIn(BaseModel):
    """Champs absents : inchangés."""

    sharing_blocked: bool | None = None
    suspended: bool | None = None
    quiz_editor: bool | None = None


class DeleteIn(BaseModel):
    # Pseudo du compte (son e-mail s'il n'en a pas), recopié par l'administrateur.
    confirm: str = Field(max_length=320)
    # Ses parcours du catalogue passent à l'administrateur au lieu de disparaître.
    keep_public: bool = True


class ResetOut(BaseModel):
    token: str
    hours: int


class SharedCourseOut(BaseModel):
    id: int
    title: str
    author: str
    public: bool
    link: bool
    followers: int
    removed_reason: str | None


class RemoveIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    reason: str = Field(min_length=3, max_length=500)


class CourseReportOut(BaseModel):
    course_id: int
    title: str
    author: str
    reasons: list[str]


class QuestionReportOut(BaseModel):
    question_id: int
    question: str
    answer: str
    explanation: str
    reasons: list[str]
    reports: int
    hidden: bool


class ReportsOut(BaseModel):
    courses: list[CourseReportOut]
    questions: list[QuestionReportOut]


class QuestionIn(BaseModel):
    # Vrai : la question revient dans les parties ; faux : elle reste retirée.
    keep: bool


class ActionOut(BaseModel):
    text: str
    created_at: datetime


class SiteOut(BaseModel):
    registration_open: bool
    allow_weak_passwords: bool
    actions: list[ActionOut]


class LoginProviderOut(BaseModel):
    kind: Kind
    label: str
    client_id: str | None
    # Un secret est enregistré ; faux aussi s'il n'est plus lisible (SECRET_KEY changée).
    ready: bool
    # À recopier telle quelle chez le service.
    callback_url: str
    console_url: str
    # Comptes qui se connectent avec ce service.
    accounts: int


class LoginProviderIn(BaseModel):
    client_id: str = Field(min_length=1, max_length=300, pattern=r"^\S+$")
    # None : garde le secret déjà enregistré.
    secret: str | None = Field(default=None, min_length=1, max_length=500, pattern=r"^\S+$")


class SiteIn(BaseModel):
    """Champs absents : inchangés."""

    registration_open: bool | None = None
    allow_weak_passwords: bool | None = None
