"""Salon participatif (SAL-06) : les IA des joueurs qui l'acceptent écrivent les questions à
tour de rôle, le moins servi d'abord. L'accord, la limite et l'ordre viennent de `ai/pool.py`.

Un lot de questions = un tour. Un abonnement Claude n'écrit que ce que son titulaire lance
lui-même : en hôte (lancer la partie) ou avec « Écrire ma part » (`service.write_share`).
"""

from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.ai import pool
from app.ai.base import AIError, AIUnavailable, Provider
from app.ai.registry import AIContext
from app.ai.roles import AISet
from app.ai.routes import log_ai_failure
from app.config import Settings
from app.culture import rules
from app.culture import service as culture
from app.culture.generate import BATCH_SIZE
from app.models import QuizRoom, User


@dataclass(frozen=True)
class AIAccess:
    """De quoi lire les IA d'un joueur sans requête de sa part."""

    settings: Settings
    factory: Callable[[], Session]


def context(room_id: int) -> AIContext:
    return AIContext("room", room_id)


def mix(room: QuizRoom) -> dict[int, int]:
    """Nombre de questions par difficulté de la prochaine partie du salon."""
    return rules.quiz_mix(room.difficulty, room.question_count)


def _writer(ai: AISet) -> Provider:
    return ai.light or ai.main  # comme la culture G (culture.routes.culture_ai)


def problem(session: Session, access: AIAccess, room_id: int, user_id: int) -> str | None:
    """Pourquoi l'IA du joueur d'accord ne peut pas servir ici, même quand il lance ; ou None."""
    return pool.problem(session, access.settings, access.factory, context(room_id), user_id)


async def write(
    session: Session,
    access: AIAccess,
    room: QuizRoom,
    launcher_id: int,
    players: Sequence[int],
    exclude: Collection[int] = (),
) -> str | None:
    """Fait écrire un lot par le prochain contributeur, puis le suivant si son IA échoue.
    Renvoie pourquoi rien n'a été écrit, ou None. Refused remonte."""
    tried = set(exclude)
    error: str | None = None
    while turn := pool.reserve(
        session, access.settings, access.factory, context(room.id), launcher_id, tried
    ):
        writer = _writer(turn.ai)
        room.writer_id = turn.user_id
        session.commit()
        try:
            await culture.write_questions(
                session,
                turn.user_id,
                players,
                writer,
                turn.ai.review,
                room.kind,
                room.theme,
                room.subject,
                mix(room),
            )
            return None
        except AIError as exc:
            # Tous les joueurs lisent ce message : pas le détail, qui parle du compte d'un autre.
            log_ai_failure(exc, writer, turn.user_id, "questions d'un salon participatif")
            user = session.get(User, turn.user_id)
            name = user.username if user and user.username else "un joueur"
            why = "a atteint sa limite" if isinstance(exc, AIUnavailable) else "n'a pas répondu"
            error = f"L'IA de {name} {why}."
            pool.cancel(session, turn)
            tried.add(turn.user_id)
        except BaseException:  # sujet refusé, délai dépassé… : le tour n'est pas compté
            pool.cancel(session, turn)
            raise
    room.writer_id = None
    session.commit()
    return error or (
        "Aucune IA participante ne peut écrire de questions : cochez « Mon IA participe », ou "
        "choisissez « L'IA de l'hôte »."
    )


def verifier(session: Session, access: AIAccess, room_id: int, launcher_id: int) -> Provider | None:
    """IA qui vérifie les anciennes questions jamais vérifiées (rare, peu cher : pas un tour)."""
    ctx = context(room_id)
    for c in pool.contributors(session, ctx):
        ai = pool.contributor_ai(
            session, access.settings, access.factory, ctx, c.user_id, launcher_id
        )
        if ai is not None:
            return ai.review or _writer(ai)
    return None


async def questions(
    session: Session,
    access: AIAccess,
    room: QuizRoom,
    launcher_id: int,
    players: list[int],
) -> dict[int, int]:
    """Questions d'une partie participative, avec leur difficulté ; lève CultureError ou Refused."""
    failed: str | None = None
    wanted = mix(room)
    # Un tour par lot : une longue partie passe par plusieurs IA.
    for n in range(rules.max_batches(room.question_count, BATCH_SIZE)):
        missing = culture.missing_level(
            session, players, room.kind, room.theme, room.subject, wanted, balance=n == 0
        )
        if missing is None:
            break
        failed = await write(session, access, room, launcher_id, players)
        if failed:
            break
    try:
        return await culture.group_questions(
            session,
            launcher_id,
            players,
            room.kind,
            room.theme,
            room.subject,
            None,
            verifier(session, access, room.id, launcher_id),
            wanted,
        )
    except culture.CultureError as exc:
        raise culture.CultureError(
            failed or "Pas assez de questions pour l'instant : relancez la partie."
        ) from exc
