"""Schémas d'entrée et de sortie des cartes de mémorisation."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.cards.rules import CardStatus, Grade


class CardIn(BaseModel):
    front: str = Field(min_length=1, max_length=500)
    back: str = Field(min_length=1, max_length=1000)
    hint: str = Field(default="", max_length=300)

    @field_validator("front", "back")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("ne doit pas être vide")
        return value

    @field_validator("hint")
    @classmethod
    def _strip(cls, value: str) -> str:
        return value.strip()


class Delay(BaseModel):
    """Quand la carte reviendrait après cette réponse."""

    minutes: int
    days: int


class CardOut(BaseModel):
    id: int
    course_id: int
    lesson_id: int | None
    lesson_title: str | None
    front: str
    back: str
    hint: str
    notion: str | None
    origin: Literal["ai", "user"]
    # Carte personnelle (ajoutée ou générée par ce compte, invisible des autres).
    mine: bool
    # Ce compte peut la modifier ou la supprimer.
    editable: bool
    status: CardStatus
    due_at: datetime | None
    next: dict[Grade, Delay]


class DeckCounts(BaseModel):
    new: int
    learning: int
    known: int


class DayCount(BaseModel):
    day: str  # AAAA-MM-JJ, jour local
    count: int


class DeckOut(BaseModel):
    """Paquet de cartes d'un cours, pour un compte (cartes du cours + ses cartes)."""

    course_id: int
    course_title: str
    role: str
    cards: list[CardOut]
    counts: DeckCounts
    # Cartes déjà vues à revoir maintenant, et nouvelles proposées à la prochaine séance.
    due: int
    new_in_session: int
    # Révisions des 7 prochains jours (sans aujourd'hui).
    upcoming: list[DayCount]
    # Leçons écrites, et celles qui n'ont pas encore de cartes (à générer).
    lessons_written: int
    lessons_without_cards: int
    generating: bool
    error: str | None


class DeckSummary(BaseModel):
    course_id: int
    course_title: str
    total: int
    due: int
    new: int
    known: int


class DecksOut(BaseModel):
    decks: list[DeckSummary]
    due: int


class SessionOut(BaseModel):
    """Cartes d'une séance : celles à revoir d'abord, puis quelques nouvelles."""

    cards: list[CardOut]


class ReviewIn(BaseModel):
    grade: Grade


class ReviewOut(BaseModel):
    card: CardOut
    # Carte pas encore due : simple entraînement, sans effet sur sa programmation.
    practice: bool
    xp: int
