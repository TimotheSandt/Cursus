"""Schémas de l'API de culture générale."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.learning.schemas import Reward

QuizKind = Literal["theme", "mix", "subject", "daily", "review", "room"]


# Difficulté choisie au lancement (CUL-24), voir culture/rules.py.
Difficulty = Literal["croissante", "facile", "moyen", "difficile"]


class ThemeOut(BaseModel):
    code: str
    label: str
    icon: str
    level: int
    level_label: str
    answered: int
    correct: int
    # Questions de la banque dans ce thème, et celles jamais vues par le compte.
    available: int
    unseen: int
    # Intérêt du compte pour ce thème, de -100 à 100, d'après ses notes (None : aucune note).
    interest: int | None = None


class DailyOut(BaseModel):
    day: str
    # Partie du défi du jour du compte (None : pas encore commencée).
    quiz_id: int | None
    finished: bool
    correct: int | None
    players: int


class SubjectOut(BaseModel):
    subject: str
    theme: str
    questions: int
    # Questions de ce sujet que le compte n'a jamais vues.
    unseen: int


class SubjectsOut(BaseModel):
    """Résultat d'une recherche : `total` peut dépasser ce qui est renvoyé."""

    total: int
    subjects: list[SubjectOut]


class PopularOut(BaseModel):
    """Sujets mis en avant (CUL-16)."""

    # Joués par plusieurs comptes aujourd'hui, puis ces 30 derniers jours (sans répétition).
    today: list[SubjectOut]
    month: list[SubjectOut]
    # Sujets choisis d'avance, quand il y a peu de sujets populaires.
    ideas: list[SubjectOut]


class QuizSummary(BaseModel):
    id: int
    kind: QuizKind
    title: str
    day: str
    correct: int
    answered: int
    total: int
    finished: bool


class PreparationOut(BaseModel):
    """Partie qui se prépare en arrière-plan (CUL-14)."""

    preparation_id: str
    status: Literal["running", "done", "failed"]
    # La partie demandée.
    kind: QuizKind
    theme: str | None
    subject: str
    quiz_id: int | None = None
    error: str | None = None


class BankIn(BaseModel):
    """Questions à ajouter à la banque commune (CUL-15)."""

    kind: Literal["general", "theme", "subject"]
    theme: str | None = None
    subject: str = Field(default="", max_length=120)
    # Écrites par lots de 12. Le maximum n'arrête que les fautes de frappe : on peut relancer.
    count: int = Field(default=12, ge=12, le=10_000)


class BankOptionOut(BaseModel):
    count: int
    # Payé avec une clé, et compris dans un abonnement (None : tarif du modèle inconnu).
    cost_usd: float | None
    included_usd: float | None


class BankJobOut(BaseModel):
    kind: Literal["general", "theme", "subject"]
    theme: str | None
    subject: str
    count: int
    status: Literal["running", "done", "stopped", "failed"]
    step: Literal["search", "write"]
    reused: int
    added: int
    sources: list[str]
    error: str | None


class BankOut(BaseModel):
    # Vide sans IA : le compte ne peut pas faire écrire de questions.
    options: list[BankOptionOut]
    job: BankJobOut | None
    # Contribution régulière à la banque (CUL-22).
    contribute: bool


class ContributeIn(BaseModel):
    on: bool


class CultureOverview(BaseModel):
    themes: list[ThemeOut]
    daily: DailyOut
    reviews_due: int
    reviews_open: int
    subjects: list[SubjectOut]
    popular: PopularOut
    recent: list[QuizSummary]
    answered: int
    correct: int
    # Le compte peut faire écrire des questions (une IA est configurée).
    has_ai: bool
    # Questions notées « intéressant », à relire (CUL-28).
    interesting: int = 0
    # Partie du compte en cours de préparation, ou dont il n'a pas encore vu l'échec.
    preparing: PreparationOut | None = None


class QuizIn(BaseModel):
    kind: Literal["theme", "mix", "subject", "daily", "review"]
    theme: str | None = None
    subject: str = Field(default="", max_length=120)
    # « niveau » : adaptée au niveau du compte, pour un thème seulement. None : « niveau » pour
    # un thème, sinon croissante. Sans effet sur le défi du jour et les révisions.
    difficulty: Difficulty | Literal["niveau"] | None = None


class AnswerStats(BaseModel):
    # Premières réponses de tous les comptes à cette question.
    count: int
    correct: int
    rate: int | None


class QuestionOut(BaseModel):
    id: int
    theme: str
    difficulty: int
    kind: Literal["vrai_faux", "qcm"]
    question: str
    choices: list[str]
    # Indices des choix, dans l'ordre où les montrer (les réponses gardent l'index de `choices`).
    order: list[int]
    # Connus seulement une fois la question répondue.
    choice: int | None = None
    correct: bool | None = None
    correct_index: int | None = None
    explanation: str | None = None
    # Écrite par un humain, seulement vérifiée par l'IA (CUL-26).
    human: bool = False
    # Passage de l'explication qui montre la réponse, à mettre en avant.
    highlight: str | None = None
    topic: str | None = None
    # Tous les cours proposés (topic en premier), une fois la question répondue.
    topics: list[str] = []
    stats: AnswerStats | None = None
    reported: bool = False
    # Note d'intérêt du compte, une fois la question répondue.
    rating: Literal["interessant", "moyen", "pas_interessant"] | None = None


class RankingOut(BaseModel):
    players: int
    average: float
    beaten: int | None


class QuizResult(BaseModel):
    correct: int
    total: int
    level_before: int | None
    level_after: int | None
    ranking: RankingOut | None
    # XP et récompenses : seulement dans la réponse qui termine la partie.
    reward: Reward | None = None


class QuizOut(BaseModel):
    id: int
    kind: QuizKind
    title: str
    theme: str | None
    subject: str
    # Difficulté choisie ; vide pour le défi du jour, les révisions et les anciennes parties.
    difficulty: str
    level: int | None
    questions: list[QuestionOut]
    result: QuizResult | None


class AnswerIn(BaseModel):
    question_id: int
    choice: int = Field(ge=0, le=3)


class AnswerOut(BaseModel):
    question: QuestionOut
    # Toutes les questions sont répondues.
    finished: bool
    result: QuizResult | None


Rating = Literal["interessant", "moyen", "pas_interessant"]


class RatingIn(BaseModel):
    # None retire la note.
    rating: Rating | None


class RatingOut(BaseModel):
    rating: Rating | None


class InterestingOut(BaseModel):
    """Question notée « intéressant » (CUL-28), avec sa réponse : le compte la connaît déjà."""

    id: int
    theme: str
    difficulty: int
    kind: Literal["vrai_faux", "qcm"]
    question: str
    choices: list[str]
    correct_index: int
    explanation: str
    highlight: str | None
    topics: list[str]
    human: bool
    # Retirée de la banque (signalée ou jugée douteuse) : l'info est peut-être fausse.
    withdrawn: bool
    rated_at: datetime


class InterestingListOut(BaseModel):
    # Trouvées avec la recherche et le thème demandés ; `questions` n'en est que le début.
    total: int
    # Toutes les questions intéressantes du compte, par thème.
    themes: dict[str, int]
    questions: list[InterestingOut]


class ReportIn(BaseModel):
    reason: str = Field(default="", max_length=500)


class ReportOut(BaseModel):
    hidden: bool
