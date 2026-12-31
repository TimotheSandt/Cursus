"""Schémas de l'API des salons de quiz."""

from typing import Literal

from pydantic import BaseModel, Field

from app.culture.schemas import Difficulty, QuestionOut
from app.rooms.rules import MAX_QUESTIONS, MIN_QUESTIONS

RoomKind = Literal["theme", "mix", "subject"]


class RoomIn(BaseModel):
    """Réglages d'un salon (à la création, ou changés par l'hôte entre deux parties)."""

    kind: RoomKind = "mix"
    theme: str | None = None
    subject: str = Field(default="", max_length=120)
    difficulty: Difficulty = "croissante"
    question_count: int = Field(default=10, ge=MIN_QUESTIONS, le=MAX_QUESTIONS)
    seconds: Literal[10, 20, 30] = 20
    # Secondes de correction avant la suite ; 0 : l'hôte passe à la main.
    reveal_seconds: Literal[0, 5, 10, 20, 30] = 10
    # Participatif : les IA des joueurs d'accord écrivent à tour de rôle.
    shared_ai: bool = False


class ContributeIn(BaseModel):
    """« Mon IA participe » : accord pour ce salon seulement, avec une limite facultative."""

    on: bool
    limit_usd: float | None = Field(default=None, gt=0, le=1000)


class MyAIOut(BaseModel):
    """Mon accord : ce que mes IA ont dépensé pour ce salon, et ma limite."""

    limit_usd: float | None
    spent_usd: float


class PlayerOut(BaseModel):
    user_id: int
    username: str
    is_host: bool
    is_me: bool
    # Vu il y a quelques secondes.
    present: bool
    # Joue la partie en cours (sinon il attend la prochaine).
    playing: bool
    # A validé sa réponse à la question affichée.
    answered: bool
    # Sans les points de la question en cours tant que la réponse n'est pas montrée.
    score: int
    rank: int | None
    # Pendant la correction seulement : points et choix de cette question.
    last_points: int | None = None
    last_choice: int | None = None
    # À la fin de la partie.
    correct: int | None = None
    # Salon participatif, hors partie : son IA participe, et lots de questions écrits.
    ai: bool = False
    ai_turns: int = 0


class RoomOut(BaseModel):
    code: str
    kind: RoomKind
    theme: str | None
    subject: str
    difficulty: Difficulty
    # Réglage pour la prochaine partie ; `total` est celui de la partie en cours ou finie.
    question_count: int
    seconds: int
    reveal_seconds: int
    shared_ai: bool
    # Joueur dont l'IA écrit (ou a écrit) les questions, en participatif.
    writer: str | None
    my_ai: MyAIOut | None = None
    status: Literal["lobby", "writing", "preparing", "prepared", "running", "finished"]
    error: str | None
    is_host: bool
    host: str
    players: list[PlayerOut]
    # Numéro de la question affichée (à partir de 1) et nombre de questions.
    number: int
    total: int
    phase: Literal["ready", "question", "reveal"] | None
    # Durée de la phase et temps restant (l'horloge du navigateur n'a pas à être juste) ;
    # None : l'hôte passe à la main.
    phase_ms: int | None
    remaining_ms: int | None
    question: QuestionOut | None
    # Fin de partie : ma partie à relire et mes XP.
    quiz_id: int | None = None
    xp: int | None = None


class RoomSummary(BaseModel):
    code: str
    title: str
    host: str
    players: int
    status: str
    # Quelqu'un y est encore, ou y était il y a peu : la bulle « revenir au salon » s'affiche.
    active: bool


class InviteOut(BaseModel):
    code: str
    title: str
    # Pseudo de celui qui invite.
    sender: str
    players: int


class RoomsOverview(BaseModel):
    rooms: list[RoomSummary]
    invites: list[InviteOut]
    # Pseudos de ceux avec qui on a déjà joué, les plus récents d'abord.
    recent_players: list[str]


class InviteIn(BaseModel):
    username: str = Field(min_length=1, max_length=100)


class AnswerIn(BaseModel):
    """Choix à la question affichée ; modifiable tant qu'il n'est pas validé."""

    question_id: int
    choice: int = Field(ge=0, le=3)
    validate_choice: bool = False


class NextIn(BaseModel):
    # Question affichée chez l'hôte : un double clic n'en saute pas deux.
    number: int
