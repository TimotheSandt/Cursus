"""Schémas de l'API des amis et des classements."""

from pydantic import BaseModel, Field

from app.friends.rules import Board, Period, Scope


class FriendIn(BaseModel):
    username: str = Field(min_length=1, max_length=100)


class PersonOut(BaseModel):
    user_id: int
    username: str


class FriendOut(PersonOut):
    """Ce qu'un ami voit de moi : pseudo, niveau, série. Jamais mon e-mail ni mes cours."""

    level: int
    title: str
    streak: int


class FriendsOut(BaseModel):
    friends: list[FriendOut]
    # Demandes reçues, à accepter ou refuser.
    received: list[PersonOut]
    # Demandes envoyées, en attente.
    sent: list[PersonOut]
    # Pseudos croisés en salon, pas encore amis.
    suggestions: list[str]


class LeaderboardRow(PersonOut):
    is_me: bool
    # XP, ou bonnes réponses pour le défi du jour.
    value: int
    rank: int | None
    level: int
    streak: int


class LeaderboardOut(BaseModel):
    board: Board
    period: Period
    scope: Scope
    # J'ai accepté d'apparaître dans le classement de tout le site.
    joined: bool
    rows: list[LeaderboardRow]


class SiteRankingIn(BaseModel):
    joined: bool
