"""Contribution de chacun à la banque (CUL-22) : même quand elle suffit, l'IA d'un compte écrit
un lot de questions neuves de temps en temps, pour tous.

Un lot après un certain nombre de parties depuis les dernières questions écrites par ce compte :
qui joue beaucoup contribue plus. Plus la banque est remplie, plus ce nombre est grand (`every`),
sans jamais s'arrêter. Qui vient d'en faire écrire (partie, banque) ne contribue pas en plus.
Le lot part après la création d'une partie lancée par le titulaire de l'IA, en arrière-plan,
sans la retarder. Jamais avec une IA prêtée par un ami, ni pour un compte qui l'a coupé dans la
page Culture G ou dont le partage est bloqué.
"""

import asyncio
import logging
import time
from collections.abc import Callable

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai.base import AIError, Provider
from app.ai.roles import LabeledProvider
from app.ai.routes import log_ai_failure
from app.culture import lots, service
from app.culture.generate import Refused
from app.culture.themes import THEME_CODES
from app.models import TriviaQuestion, TriviaQuiz, User, UserSettings

logger = logging.getLogger(__name__)

# Parties entre deux lots d'un compte : banque presque vide, puis bien remplie.
MIN_EVERY, MAX_EVERY = 5, 50
# Une partie de plus entre deux lots pour ce nombre de questions générales en banque.
QUESTIONS_PER_STEP = 40
LIMIT = 20 * 60.0
# Après un essai (réussi ou non), secondes avant le suivant : une IA en panne n'est pas
# redemandée à chaque partie.
PAUSE = 6 * 3600.0

_tasks: dict[int, asyncio.Task[None]] = {}
_last_try: dict[int, float] = {}


def clear() -> None:
    _tasks.clear()
    _last_try.clear()


def enabled(session: Session, user_id: int) -> bool:
    stored = session.get(UserSettings, user_id)
    return stored is None or stored.culture_contribute


def set_enabled(session: Session, user_id: int, on: bool) -> None:
    stored = session.get(UserSettings, user_id)
    if stored is None:
        stored = UserSettings(user_id=user_id)
        session.add(stored)
    stored.culture_contribute = on
    session.commit()


def own(provider: Provider | None) -> Provider | None:
    """La même IA sans ses secours (peut-être prêtés), ou None si c'est un ami qui paie."""
    if not isinstance(provider, LabeledProvider):
        return provider
    # Sans suivi de dépense, on ne sait pas qui paie : dans le doute, non.
    if provider.usage is None or provider.usage.paid_by_id is not None:
        return None
    return LabeledProvider(provider.inner, provider.label, provider.usage)


def every(questions: int) -> int:
    """Parties entre deux lots, selon le nombre de questions générales en banque."""
    return min(MAX_EVERY, max(MIN_EVERY, questions // QUESTIONS_PER_STEP))


def is_due(session: Session, user_id: int) -> bool:
    """Assez de parties depuis les dernières questions écrites par ce compte."""
    user = session.get(User, user_id)
    if user is None or user.sharing_blocked or not enabled(session, user_id):
        return False
    last = session.scalar(
        select(func.max(TriviaQuestion.created_at)).where(TriviaQuestion.created_by == user_id)
    )
    played = select(func.count()).select_from(TriviaQuiz).where(TriviaQuiz.user_id == user_id)
    if last is not None:
        played = played.where(TriviaQuiz.created_at > last)
    return (session.scalar(played) or 0) >= every(sum(_theme_counts(session).values()))


def _theme_counts(session: Session) -> dict[str, int]:
    """Questions générales en service, par thème."""
    return {
        theme: int(n)
        for theme, n in session.execute(
            select(TriviaQuestion.theme, func.count())
            .where(TriviaQuestion.status == "active", TriviaQuestion.subject_key == "")
            .group_by(TriviaQuestion.theme)
        )
    }


def _poorest_theme(session: Session) -> str:
    """Thème général qui a le moins de questions."""
    counts = _theme_counts(session)
    return min(THEME_CODES, key=lambda code: counts.get(code, 0))


def after_quiz(
    factory: Callable[[], Session],
    user_id: int,
    writer: Provider | None,
    reviewer: Provider | None,
) -> None:
    """À appeler quand une partie lancée par ce compte est prête (depuis la boucle asyncio)."""
    mine = own(writer)
    if mine is None or user_id in _tasks:
        return
    if time.monotonic() - _last_try.get(user_id, -PAUSE) < PAUSE:
        return
    with factory() as session:
        if not is_due(session, user_id):
            return
    _last_try[user_id] = time.monotonic()
    _tasks[user_id] = asyncio.create_task(_write(factory, user_id, mine, own(reviewer)))


async def _write(
    factory: Callable[[], Session], user_id: int, writer: Provider, reviewer: Provider | None
) -> None:
    try:
        with factory() as session:
            async with asyncio.timeout(LIMIT):
                # Travail discret, sans relance : elle serait payée sans être demandée.
                with lots.relayed(again=False):
                    await service.fill_bank(
                        session, user_id, writer, reviewer, _poorest_theme(session), ""
                    )
    except AIError as exc:
        log_ai_failure(exc, writer, user_id, "contribution à la banque de questions")
    except (Refused, TimeoutError) as exc:
        logger.warning("Contribution à la banque impossible (compte %s) : %r", user_id, exc)
    except Exception:
        logger.exception("Contribution à la banque de questions (compte %s)", user_id)
    finally:
        _tasks.pop(user_id, None)
