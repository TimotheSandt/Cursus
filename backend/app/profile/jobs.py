"""Relectures de suggestions et adaptations de leçons, en arrière-plan.

Comme les générations de cours (app/courses/jobs.py) : la requête répond tout de suite et
l'interface relit l'état. L'état « en cours » est en mémoire (un seul processus) ; après un
redémarrage, une relecture restée « pending » ou une adaptation sans contenu peut être
relancée.
"""

import logging
from collections.abc import Callable
from threading import Lock

from sqlalchemy.orm import Session

from app.ai.base import AIError, Provider
from app.ai.roles import AISet
from app.ai.routes import log_ai_failure
from app.courses import jobs as course_jobs
from app.models import LessonAdaptation, Suggestion
from app.profile import apply, service

logger = logging.getLogger("cursus.ai")

SessionFactory = Callable[[], Session]
INTERNAL_ERROR = "Erreur interne (voir les journaux du serveur)."


class ProfileJobs:
    def __init__(self) -> None:
        # Suggestions en cours de relecture, puis d'application à leur leçon.
        self.reviews: set[int] = set()
        self._claims = Lock()
        # (compte, leçon)
        self.adaptations: set[tuple[int, int]] = set()

    def claim(self, suggestion_id: int) -> bool:
        """Réserve la suggestion ; False si elle est déjà en cours (double clic)."""
        with self._claims:
            if suggestion_id in self.reviews:
                return False
            self.reviews.add(suggestion_id)
            return True

    def clear(self) -> None:
        self.reviews.clear()
        self.adaptations.clear()


jobs = ProfileJobs()


async def run_review(
    factory: SessionFactory,
    provider: Provider,
    suggestion_id: int,
    user_id: int,
    writer: AISet | None = None,
) -> None:
    """Relit la suggestion ; acceptée, l'applique à la leçon avec les IA du cours (`writer`,
    None si la leçon n'est pas modifiable par ce compte)."""
    try:
        with factory() as session:
            suggestion = session.get(Suggestion, suggestion_id)
            if suggestion is None:
                return
            try:
                await service.review(session, provider, suggestion, writer is not None)
            except AIError as exc:
                log_ai_failure(exc, provider, user_id, "relecture d'une suggestion")
                session.rollback()
                suggestion.status, suggestion.reason = "failed", str(exc)
                suggestion.apply_status = None
                session.commit()
            except Exception:
                logger.exception("Relecture de la suggestion %s", suggestion_id)
                session.rollback()
                suggestion.status, suggestion.reason = "failed", INTERNAL_ERROR
                suggestion.apply_status = None
                session.commit()
            if writer is not None and suggestion.apply_status == "running":
                await _apply(session, writer, suggestion, user_id)
    finally:
        jobs.reviews.discard(suggestion_id)


async def _apply(session: Session, ai: AISet, suggestion: Suggestion, user_id: int) -> None:
    """Applique la suggestion à sa leçon, sous le verrou de la leçon (jamais en même temps
    qu'une réécriture) ; un échec est noté sur la suggestion, la leçon reste telle quelle."""
    provider: Provider = ai.main
    try:
        async with course_jobs.jobs.locks.hold(suggestion.lesson_id or 0):
            session.expire_all()  # la leçon a pu être réécrite pendant l'attente
            lesson = apply.target(session, suggestion)
            if lesson is not None:
                provider = course_jobs.writer_of(ai, lesson)
            await apply.apply(session, provider, suggestion)
        return
    except AIError as exc:
        log_ai_failure(exc, provider, user_id, "application d'une suggestion")
        error = str(exc)
    except Exception:
        logger.exception("Application de la suggestion %s", suggestion.id)
        error = INTERNAL_ERROR
    session.rollback()
    suggestion.apply_status, suggestion.apply_note = "failed", error
    session.commit()


async def run_apply(factory: SessionFactory, ai: AISet, suggestion_id: int, user_id: int) -> None:
    """Applique une suggestion déjà acceptée (à la demande, ou après un échec)."""
    try:
        with factory() as session:
            suggestion = session.get(Suggestion, suggestion_id)
            if suggestion is not None:
                await _apply(session, ai, suggestion, user_id)
    finally:
        jobs.reviews.discard(suggestion_id)


async def run_adaptation(
    factory: SessionFactory, provider: Provider, user_id: int, lesson_id: int
) -> None:
    try:
        with factory() as session:
            adaptation = session.get(LessonAdaptation, (user_id, lesson_id))
            if adaptation is None:
                return
            try:
                await service.adapt(session, provider, adaptation)
            except AIError as exc:
                log_ai_failure(exc, provider, user_id, "adaptation d'une leçon")
                session.rollback()
                adaptation.error = str(exc)
                session.commit()
            except Exception:
                logger.exception("Adaptation de la leçon %s", lesson_id)
                session.rollback()
                adaptation.error = INTERNAL_ERROR
                session.commit()
    finally:
        jobs.adaptations.discard((user_id, lesson_id))
