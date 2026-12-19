"""Répétition espacée des cartes : fonctions pures, testées sans base.

Inspirée de SM-2 (Anki), avec trois réponses comme sur la maquette M10 :
- « Je ne savais pas » : la carte revient dans la séance (1 min), sa facilité baisse ;
- « Hésitant » : elle revient demain, ou un peu plus tard qu'avant ;
- « Je savais » : 4 jours la première fois, puis l'intervalle est multiplié par la facilité.
Une carte revue à au moins 21 jours d'intervalle est « maîtrisée ». Rien ne coûte d'XP.
"""

from dataclasses import dataclass
from typing import Literal

Grade = Literal["again", "hard", "good"]
CardStatus = Literal["new", "learning", "known"]

AGAIN_MINUTES = 1
FIRST_GOOD_DAYS = 4  # première fois « Je savais »
RELEARN_DAYS = 1  # « Je savais » juste après un oubli
HARD_FACTOR = 1.2
EASE_START = 2.5
EASE_MIN = 1.3
EASE_AGAIN = 0.2
EASE_HARD = 0.15
KNOWN_DAYS = 21  # intervalle à partir duquel la carte est maîtrisée
MAX_DAYS = 365
NEW_PER_SESSION = 10  # nouvelles cartes proposées par séance
XP_CARD = 1  # carte revue quand elle était due (ou nouvelle)


@dataclass(frozen=True)
class CardMemory:
    """Où en est un compte sur une carte."""

    interval: float = 0.0  # jours ; 0 : à revoir dans la séance
    ease: float = EASE_START
    reps: int = 0  # « Je savais » d'affilée
    lapses: int = 0  # oublis d'une carte déjà sue
    seen: bool = False  # déjà répondue au moins une fois


@dataclass(frozen=True)
class Scheduled:
    memory: CardMemory
    # Délai avant le retour : en minutes (dans la séance) ou en jours (jours locaux).
    minutes: int = 0
    days: int = 0


def schedule(before: CardMemory, grade: Grade) -> Scheduled:
    """Nouvel état d'une carte après une réponse, et quand elle revient."""
    if grade == "again":
        learned = before.interval >= 1
        after = CardMemory(
            interval=0.0,
            ease=max(EASE_MIN, before.ease - EASE_AGAIN),
            reps=0,
            lapses=before.lapses + int(learned),
            seen=True,
        )
        return Scheduled(after, minutes=AGAIN_MINUTES)
    if grade == "hard":
        if before.interval < 1:
            days = 1
        else:
            days = max(round(before.interval * HARD_FACTOR), int(before.interval) + 1)
        days = min(MAX_DAYS, days)
        after = CardMemory(
            interval=float(days),
            ease=max(EASE_MIN, before.ease - EASE_HARD),
            reps=before.reps,
            lapses=before.lapses,
            seen=True,
        )
        return Scheduled(after, days=days)
    if before.interval < 1:
        # Jamais vue : 4 jours ; ratée (ou hésitante) juste avant : demain.
        days = RELEARN_DAYS if before.seen else FIRST_GOOD_DAYS
    else:
        days = max(round(before.interval * before.ease), int(before.interval) + 1)
    days = min(MAX_DAYS, days)
    after = CardMemory(
        interval=float(days),
        ease=before.ease,
        reps=before.reps + 1,
        lapses=before.lapses,
        seen=True,
    )
    return Scheduled(after, days=days)


def status_of(memory: CardMemory | None) -> CardStatus:
    if memory is None:
        return "new"
    return "known" if memory.interval >= KNOWN_DAYS else "learning"


def previews(memory: CardMemory | None) -> dict[Grade, Scheduled]:
    """Délai de chaque réponse, affiché sur les boutons (« dans 4 jours »)."""
    current = memory or CardMemory()
    return {grade: schedule(current, grade) for grade in ("again", "hard", "good")}
