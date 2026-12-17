"""Relectures de suggestions et adaptations de leçons, en arrière-plan.

Comme les générations de cours (app/courses/jobs.py) : la requête répond tout de suite et
l'interface relit l'état. L'état « en cours » est en mémoire (un seul processus) ; après un
redémarrage, une relecture restée « pending » ou une adaptation sans contenu peut être
relancée.
"""

import logging
from collections.abc import Callable

from sqlalchemy.orm import Session

from app.ai.base import AIError, Provider
from app.ai.routes import log_ai_failure
from app.models import LessonAdaptation, Suggestion
from app.profile import service

logger = logging.getLogger("cursus.ai")

SessionFactory = Callable[[], Session]
INTERNAL_ERROR = "Erreur interne (voir les journaux du serveur)."


class ProfileJobs:
    def __init__(self) -> None:
        self.reviews: set[int] = set()
        # (compte, leçon)
        self.adaptations: set[tuple[int, int]] = set()

    def clear(self) -> None:
        self.reviews.clear()
        self.adaptations.clear()


jobs = ProfileJobs()


async def run_review(
    factory: SessionFactory, provider: Provider, suggestion_id: int, user_id: int
) -> None:
    try:
        with factory() as session:
            suggestion = session.get(Suggestion, suggestion_id)
            if suggestion is None:
                return
            try:
                await service.review(session, provider, suggestion)
            except AIError as exc:
                log_ai_failure(exc, provider, user_id, "relecture d'une suggestion")
                session.rollback()
                suggestion.status, suggestion.reason = "failed", str(exc)
                session.commit()
            except Exception:
                logger.exception("Relecture de la suggestion %s", suggestion_id)
                session.rollback()
                suggestion.status, suggestion.reason = "failed", INTERNAL_ERROR
                session.commit()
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
