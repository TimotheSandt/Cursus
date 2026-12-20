"""Schémas d'entrée et de sortie des mécaniques d'apprentissage."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.learning.rules import Difficulty, Mastery


class AnswerIn(BaseModel):
    """Résultat d'un exercice d'une étape : sa place dans les blocs et la réponse donnée."""

    index: int = Field(ge=0)
    correct: bool
    given: str = Field(default="", max_length=500)


class XPGain(BaseModel):
    reason: str
    label: str
    amount: int


class DayGoal(BaseModel):
    day: str
    xp: int
    goal: int
    reached: bool


class StreakOut(BaseModel):
    current: int
    best: int
    freezes: int
    active_today: bool


class BadgeOut(BaseModel):
    code: str
    title: str
    description: str
    icon: str
    earned_at: datetime | None


class NotionState(BaseModel):
    notion: str
    mastery: Mastery


class XPFactor(BaseModel):
    """Multiplicateur d'XP d'une étape : niveau du cours et difficulté du module."""

    value: float
    level: str
    difficulty: Difficulty


class PlayerOut(BaseModel):
    """Niveau du compte, d'après ses XP en tout."""

    level: int
    title: str
    into: int
    needed: int


class QuestOut(BaseModel):
    """Quête du jour et son avancement."""

    code: str
    title: str
    icon: str
    target: int
    progress: int
    done: bool
    xp: int


class Reward(BaseModel):
    """Ce que rapporte une étape terminée ou une révision : affiché en fin de leçon (M12)."""

    xp: int
    gains: list[XPGain]
    total_xp: int
    today: DayGoal
    goal_just_reached: bool
    streak: StreakOut
    # Premier gain du jour : la série monte (ou démarre).
    streak_extended: bool
    new_badges: list[BadgeOut]
    notions: list[NotionState]
    new_mistakes: int
    mistakes_fixed: int
    # Étape d'un cours seulement (pas pour une révision d'erreur ou de carte).
    factor: XPFactor | None = None
    # Niveau du compte après ce gain, et s'il vient de monter.
    player: PlayerOut
    level_up: bool
    # Quêtes du jour après ce gain ; celles qui viennent d'être finies et leurs XP (en plus
    # de `xp`, qui ne compte que l'étape).
    quests: list[QuestOut]
    quests_completed: list[str]
    quest_xp: int


class LearningStats(BaseModel):
    """Barre du haut et accueil : XP, objectif du jour, série, badges, erreurs à revoir."""

    total_xp: int
    today: DayGoal
    streak: StreakOut
    badges: list[BadgeOut]
    mistakes_due: int
    mistakes_open: int
    # Cartes de mémorisation déjà vues, à revoir maintenant.
    cards_due: int = 0
    player: PlayerOut
    quests: list[QuestOut]
    # Seulement avec /api/learning/badges (calcul sur tous les cours suivis).
    notions_mastered: int | None = None


MAX_DAILY_GOAL = 100_000


class LearnerSettingsIO(BaseModel):
    # Libre au-delà de 200 (Timothe, 2026-12-19) ; borne haute contre les fautes de frappe.
    daily_goal: int = Field(ge=1, le=MAX_DAILY_GOAL)
    timezone: str = Field(min_length=1, max_length=64)


class MistakeOut(BaseModel):
    id: int
    course_id: int
    course_title: str
    level_title: str
    lesson_id: int
    lesson_title: str
    lesson_kind: str
    notions: list[str]
    block: dict[str, Any]
    given: str
    status: Literal["open", "fixed"]
    streak: int
    times_wrong: int
    due: str
    due_today: bool
    created_at: datetime


class NotionCount(BaseModel):
    notion: str
    count: int


class MistakeBook(BaseModel):
    """Carnet d'erreurs (M13)."""

    due: list[MistakeOut]
    later: list[MistakeOut]
    fixed: list[MistakeOut]
    fixed_total: int
    # Notions où les erreurs à revoir se regroupent (« pourquoi je me trompe »).
    by_notion: list[NotionCount]


class MistakeReviewIn(BaseModel):
    correct: bool
    given: str = Field(default="", max_length=500)


class MistakeReviewOut(BaseModel):
    mistake: MistakeOut
    # Révision d'une erreur pas encore à revoir : entraînement libre, sans effet.
    practice: bool
    reward: Reward | None


class MapCourse(BaseModel):
    id: int
    title: str
    role: str
    level: str
    level_end: str
    lessons_completed: int
    lessons_total: int
    next_lesson_id: int | None
    # Notions de tous les niveaux du cours, avec leur maîtrise.
    notions: list[NotionState]


class MapDiscipline(BaseModel):
    name: str
    courses: list[MapCourse]
    # Cours publics de cette discipline que le compte ne suit pas encore.
    public_courses: int


class MapDomain(BaseModel):
    key: str
    label: str
    courses: int
    disciplines: list[MapDiscipline]


class KnowledgeMap(BaseModel):
    """Carte du savoir (M03) : domaine › discipline › cours › notions."""

    domains: list[MapDomain]


class ClassificationIn(BaseModel):
    domain: Literal[
        "sciences", "ingenierie", "programmation", "arts", "langues", "sciences_humaines", "autre"
    ]
    discipline: str = Field(min_length=1, max_length=100)


class TimezoneMatch(BaseModel):
    """Ville trouvée pour le choix du fuseau, avec la grande ville qui a la même heure."""

    city: str
    country: str
    timezone: str
    reference: str | None
