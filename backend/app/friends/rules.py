"""Règles des amis et des classements (sans base de données)."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Literal

Board = Literal["global", "courses", "culture", "reviews", "daily"]
Period = Literal["week", "month", "all"]
Scope = Literal["friends", "site"]

MAX_FRIENDS = 200
# Comptes montrés dans le classement de tout le site (plus soi-même et celui juste devant).
SITE_ROWS = 50
# Demandes envoyées et sans réponse : évite qu'un compte en envoie à tout le monde.
MAX_PENDING = 50
# Après un refus, la même personne ne peut pas redemander avant ce délai.
DECLINED_DAYS = 30

# XP comptés dans chaque classement, par raison du gain (learning/rules.py). « global » compte
# tout, y compris les quêtes du jour ; « daily » compte les bonnes réponses au défi du jour.
REASONS: dict[Board, frozenset[str]] = {
    "courses": frozenset(
        {"lesson", "exercises", "perfect", "passed", "replay", "improved", "level"}
    ),
    "culture": frozenset(
        {"culture", "culture_answers", "culture_perfect", "culture_daily", "room_win"}
    ),
    "reviews": frozenset({"mistake_review", "mistake_fixed", "card_review", "coach"}),
}


def pair(a: int, b: int) -> tuple[int, int]:
    """Clé d'une amitié : la même dans les deux sens."""
    return (a, b) if a < b else (b, a)


def since(period: Period, today: date) -> date | None:
    """Premier jour compté : lundi, ou le 1er du mois ; None depuis toujours."""
    if period == "week":
        return today - timedelta(days=today.weekday())
    return today.replace(day=1) if period == "month" else None


@dataclass(frozen=True)
class Place:
    user_id: int
    value: int
    # None : pas classé (rien gagné sur la période).
    rank: int | None


def places(values: Mapping[int, int]) -> list[Place]:
    """Du premier au dernier. Les ex æquo ont la même place, et la suivante est sautée."""
    ordered = sorted(values.items(), key=lambda item: -item[1])
    out: list[Place] = []
    for position, (user_id, value) in enumerate(ordered, start=1):
        if value <= 0:
            rank = None
        elif out and out[-1].value == value:
            rank = out[-1].rank
        else:
            rank = position
        out.append(Place(user_id, value, rank))
    return out


def shortened(ranked: list[Place], me: int, count: int) -> list[Place]:
    """Les `count` premiers classés, puis soi-même et celui qu'on doit rattraper."""
    top = [p for p in ranked if p.rank is not None][:count]
    mine = next((p for p in ranked if p.user_id == me), None)
    if mine is None or mine in top:
        return top
    ahead = [p for p in ranked if p.value > mine.value]
    return top + [p for p in ahead[-1:] if p not in top] + [mine]
