"""Générations en arrière-plan : plan du cours, leçons, cours complet.

Une génération peut durer plusieurs minutes, au-delà de ce qu'accepte Cloudflare pour une
requête (100 s). La requête lance donc le travail et répond tout de suite ; l'interface suit
l'avancement en relisant le cours ou la leçon.

L'état « en cours » est gardé en mémoire : il vaut pour un seul processus (un worker uvicorn,
comme en prod). Après un redémarrage, un plan resté « planning » est affiché comme interrompu
et peut être relancé.
"""

import asyncio
import logging
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager

from sqlalchemy.orm import Session

from app.ai.base import AIError, Provider
from app.ai.routes import log_ai_failure
from app.courses import service
from app.models import Course, Lesson

logger = logging.getLogger("cursus.ai")

SessionFactory = Callable[[], Session]
INTERNAL_ERROR = "Erreur interne pendant la génération (voir les journaux du serveur)."


class _LessonLocks:
    """Un verrou par leçon en cours de génération, supprimé quand plus personne ne l'attend."""

    def __init__(self) -> None:
        self._locks: dict[int, tuple[asyncio.Lock, int]] = {}

    @asynccontextmanager
    async def hold(self, key: int) -> AsyncIterator[None]:
        lock, users = self._locks.get(key, (asyncio.Lock(), 0))
        self._locks[key] = (lock, users + 1)
        try:
            async with lock:
                yield
        finally:
            lock, users = self._locks[key]
            if users == 1:
                del self._locks[key]
            else:
                self._locks[key] = (lock, users - 1)

    def __len__(self) -> int:
        return len(self._locks)


class Jobs:
    def __init__(self) -> None:
        # Cours dont le plan ou la génération complète tourne.
        self.courses: set[int] = set()
        # Leçons en cours de génération (seules ou dans une génération complète).
        self.lessons: set[int] = set()
        self.locks = _LessonLocks()


jobs = Jobs()


async def _generate_one(
    session: Session, provider: Provider, lesson: Lesson, user_id: int, force: bool
) -> str | None:
    """Génère une leçon sous son verrou ; renvoie le message d'erreur éventuel."""
    async with jobs.locks.hold(lesson.id):
        session.refresh(lesson)
        if lesson.blocks is not None and not force:
            return None
        jobs.lessons.add(lesson.id)
        try:
            await service.generate_lesson(session, provider, lesson)
        except AIError as exc:
            log_ai_failure(exc, provider, user_id, f"génération de « {lesson.title} »")
            session.rollback()
            lesson.generation_error = str(exc)
            session.commit()
            return str(exc)
        except Exception:
            logger.exception("Génération de la leçon %s", lesson.id)
            session.rollback()
            lesson.generation_error = INTERNAL_ERROR
            session.commit()
            return INTERNAL_ERROR
        finally:
            jobs.lessons.discard(lesson.id)
    return None


async def _generate_remaining(
    session: Session, provider: Provider, course: Course, user_id: int
) -> None:
    """Génère, dans l'ordre, les leçons et tests pas encore écrits ; s'arrête à la 1re erreur."""
    for lesson in service.ordered_lessons(course):
        if lesson.blocks is not None:
            continue
        error = await _generate_one(session, provider, lesson, user_id, force=False)
        if error:
            course.error = f"{lesson.title} : {error}"
            session.commit()
            return


async def run_plan(
    factory: SessionFactory, provider: Provider, course_id: int, user_id: int
) -> None:
    """Plan du cours, puis tout le contenu si la génération complète est demandée."""
    try:
        with factory() as session:
            course = session.get(Course, course_id)
            if course is None:
                return
            try:
                await service.plan_course(session, provider, course)
            except AIError as exc:
                log_ai_failure(exc, provider, user_id, "création de cours")
                session.rollback()
                course.status, course.error = "failed", str(exc)
                session.commit()
                return
            except Exception:
                logger.exception("Plan du cours %s", course_id)
                session.rollback()
                course.status, course.error = "failed", INTERNAL_ERROR
                session.commit()
                return
            if course.full_generation:
                await _generate_remaining(session, provider, course, user_id)
    finally:
        jobs.courses.discard(course_id)


async def run_full(
    factory: SessionFactory, provider: Provider, course_id: int, user_id: int
) -> None:
    """Génère tout ce qui manque d'un cours déjà planifié (reprend après une erreur)."""
    try:
        with factory() as session:
            course = session.get(Course, course_id)
            if course is None:
                return
            await _generate_remaining(session, provider, course, user_id)
    finally:
        jobs.courses.discard(course_id)


async def run_lesson(
    factory: SessionFactory, provider: Provider, lesson_id: int, user_id: int, force: bool
) -> None:
    try:
        with factory() as session:
            lesson = session.get(Lesson, lesson_id)
            if lesson is not None:
                await _generate_one(session, provider, lesson, user_id, force)
    finally:
        jobs.lessons.discard(lesson_id)
