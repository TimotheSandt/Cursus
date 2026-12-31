"""Écriture d'un cours par l'app de l'élève : ce que l'élève a demandé, dans l'ordre du cours.

Mêmes services qu'une génération par le serveur (plan, leçons, contrôles, relecture, corrections) ;
seul le fournisseur change (`desk.DeskProvider`).
"""

import asyncio
import logging
from collections.abc import Callable
from dataclasses import dataclass, replace

from sqlalchemy.orm import Session

from app.ai.base import AIError
from app.ai.roles import AISet
from app.claude_app.desk import LABEL_END, STOPPED, DeskProvider, Seat, desk
from app.courses import jobs, service, sources
from app.models import Course, CourseLevel, Lesson, User, UserSettings

logger = logging.getLogger("cursus.ai")

SessionFactory = Callable[[], Session]
# État d'un cours dont le plan attend l'app de l'élève.
WAITING = "waiting"
# Leçons écrites au plus par demande (une discussion a une fin).
MAX_LESSONS = 20


class Refused(Exception):
    """Demande impossible ; le message dit pourquoi (montré à l'app et à l'élève)."""


def set_claude(course: Course, enabled: bool) -> None:
    options = {k: v for k, v in (course.ai_options or {}).items() if k != "claude_app"}
    if enabled:
        options["claude_app"] = True
    course.ai_options = options or None


@dataclass(frozen=True)
class Order:
    """Ce que l'élève demande à son app d'écrire."""

    # Leçons à écrire (0 : seulement le plan) ; tests, résumé express et examen suivent.
    lessons: int = 0
    level_id: int | None = None
    # Une seule étape précise, réécrite si elle existe déjà.
    lesson_id: int | None = None
    remark: str | None = None


def start(
    factory: SessionFactory, user: User, course: Course, order: Order, ai: AISet | None, app: str
) -> Seat:
    """Lance l'écriture par `app` en arrière-plan ; la première consigne arrive sur le bureau.
    `ai` : IA du compte pour ce cours, dont seule la relecture sert (None : aucune IA)."""
    if desk.running(course.id) or course.id in jobs.jobs.courses:
        raise Refused("Une écriture est déjà en cours sur ce cours.")
    seat = Seat(user_id=user.id, course_id=course.id, app=app, wanted=order.lessons)
    desk.seats[course.id] = seat
    jobs.jobs.courses.add(course.id)
    seat.task = asyncio.create_task(_run(factory, seat, order, ai))
    return seat


def _writers(session: Session, seat: Seat, ai: AISet | None) -> AISet:
    """L'app écrit tout. La relecture suit les réglages : l'IA de revue si le compte en a une
    (sur ce qu'elle lit d'habitude), sinon l'app relit chaque leçon juste après l'avoir écrite."""
    app = DeskProvider(seat, session.commit)
    if ai is None:
        stored = session.get(UserSettings, seat.user_id)
        ai = AISet(
            main=app,
            review_auto=stored.review_auto if stored else True,
            review_iterations=stored.review_iterations if stored else 1,
        )
    course = session.get(Course, seat.course_id)
    refused = course is not None and (course.ai_options or {}).get("use_review") is False
    if ai.review is None and not refused:
        ai = replace(ai, review=app, review_scope="lecon")
    return replace(ai, main=app, light=None)


async def _run(factory: SessionFactory, seat: Seat, order: Order, ai: AISet | None) -> None:
    try:
        with factory() as session:
            course = session.get(Course, seat.course_id)
            if course is None:
                return
            try:
                await _write(session, seat, _writers(session, seat, ai), course, order)
            except Exception:
                logger.exception("Écriture du cours %s par l'app de l'élève", seat.course_id)
                session.rollback()
                seat.error = seat.error or jobs.INTERNAL_ERROR
            _settle(session, seat)
    except Exception:
        # Cours supprimé pendant l'écriture, base injoignable…
        logger.exception("Fin de l'écriture du cours %s", seat.course_id)
        seat.error = seat.error or jobs.INTERNAL_ERROR
    finally:
        jobs.jobs.courses.discard(seat.course_id)
        seat.finish()


def _settle(session: Session, seat: Seat) -> None:
    """Remet le cours dans un état d'attente clair : ce qui n'est pas écrit attend l'app. Un
    simple arrêt n'est pas un échec : il ne laisse pas de message d'erreur sur le cours."""
    session.expire_all()
    course = session.get(Course, seat.course_id)
    if course is None:
        return
    if course.status != "ready":
        course.status = WAITING
    course.error = None if seat.error == STOPPED else seat.error
    for level in course.levels:
        if level.status in ("planning", "failed"):
            level.status, level.error = service.TODO, None
    if seat.stopped:
        for lesson in service.ordered_lessons(course):
            if lesson.generation_error == seat.error:
                lesson.generation_error = None
            if lesson.review_error and seat.error and seat.error in lesson.review_error:
                lesson.review_error = None
    session.commit()


async def _write(session: Session, seat: Seat, ai: AISet, course: Course, order: Order) -> None:
    if course.status != "ready":
        course.status, course.error = "planning", None
        session.commit()
        seat.activity = "découpage du cours"
        await _plan_course(session, seat, ai, course)
        if seat.error:
            return
    if order.lesson_id is not None:
        await _one_lesson(session, seat, ai, course, order)
        return
    if service.is_chapters(course):
        # Rien n'est écrit à l'avance dans un cours en chapitres : tous ses plans, c'est tout.
        for level in service.core_levels(course):
            if not await _ready(session, seat, ai, level):
                return
        return
    left = order.lessons
    for level in _levels(session, seat, ai, course, order.level_id):
        if left <= 0 and (order.lessons or level.status == "ready"):
            return
        if not await _ready(session, seat, ai, level):
            return
        if not order.lessons:
            return  # seulement le plan : le premier niveau pas encore planifié
        left = await _fill(session, seat, ai, level, left)
        if seat.error:
            return


async def _plan_course(session: Session, seat: Seat, ai: AISet, course: Course) -> None:
    try:
        await service.plan_course(session, ai.main, course)
    except AIError as exc:
        session.rollback()
        seat.error = seat.error or str(exc)
        return
    await sources.auto_rank(session, ai.main, course)


def _levels(
    session: Session, seat: Seat, ai: AISet, course: Course, level_id: int | None
) -> list[CourseLevel]:
    """Niveaux à écrire, dans l'ordre : à partir du niveau demandé, sinon de là où en est
    l'élève sur son chemin (un niveau déjà validé n'a plus besoin d'être écrit)."""
    progress = service.progress_of(session, seat.user_id, course)
    if level_id is not None:
        level = next((lv for lv in course.levels if lv.id == level_id), None)
        if level is None:
            return []
        if service.is_further(level):
            return [level]
        route = service.levels_to(course, service.full_route(course, service.path_of(level)))
        return route[route.index(level) :]
    here = service.full_route(course, service.chosen_path(course, progress))
    return [
        lv
        for lv in service.levels_to(course, here)
        if service.validated_by(lv, progress) is None and not _complete(lv, ai)
    ]


def _to_review(ai: AISet, lesson: Lesson) -> bool:
    """Leçon écrite par l'app mais pas relue : l'écriture s'est arrêtée juste avant."""
    return (
        ai.review_auto
        and ai.review_scope == "lecon"
        and lesson.blocks is not None
        and lesson.review is None
        and (lesson.generated_by or "").endswith(LABEL_END)
    )


def _complete(level: CourseLevel, ai: AISet) -> bool:
    return level.status == "ready" and all(
        le.blocks is not None and not _to_review(ai, le) for le in service.level_lessons(level)
    )


async def _ready(session: Session, seat: Seat, ai: AISet, level: CourseLevel) -> bool:
    """Plan du niveau, s'il manque."""
    if level.status == "ready":
        return True
    seat.activity = f"plan de « {level.title} »"
    error = await jobs.plan_one(session, ai, level, seat.user_id)
    if error:
        seat.error = seat.error or error
    return error is None


async def _fill(session: Session, seat: Seat, ai: AISet, level: CourseLevel, left: int) -> int:
    """Écrit au plus `left` leçons du niveau. Le test d'une section suit sa dernière leçon (il
    faut le réussir pour avancer) ; résumé express et examen suivent la dernière section."""
    jobs.jobs.levels.add(level.id)
    try:
        for module in [m for m in level.modules if m.kind == "module"]:
            for lesson in module.lessons:
                if lesson.blocks is not None:
                    await _late_review(session, seat, ai, lesson)
                    continue
                if lesson.kind == "lesson":
                    if left <= 0:
                        return 0
                    left -= 1
                if not await _step(session, seat, ai, lesson):
                    return left
        for lesson in service.level_lessons(level):
            if lesson.blocks is not None:
                await _late_review(session, seat, ai, lesson)
            elif not await _step(session, seat, ai, lesson):
                return left
        return left
    finally:
        jobs.jobs.levels.discard(level.id)


async def _late_review(session: Session, seat: Seat, ai: AISet, lesson: Lesson) -> None:
    if not seat.error and _to_review(ai, lesson):
        seat.activity = f"relecture de « {lesson.title} »"
        await jobs.review_written(session, ai, lesson, seat.user_id)


async def _step(session: Session, seat: Seat, ai: AISet, lesson: Lesson) -> bool:
    seat.activity = f"écriture de « {lesson.title} »"
    error = await jobs.write_lesson(session, ai, lesson, seat.user_id)
    return _noted(session, seat, lesson, error)


def _noted(session: Session, seat: Seat, lesson: Lesson, error: str | None) -> bool:
    session.refresh(lesson)
    if error is None and lesson.blocks is not None:
        seat.written.append(lesson.title)
    if error:
        seat.error = seat.error or error
    return seat.error is None


async def _one_lesson(
    session: Session, seat: Seat, ai: AISet, course: Course, order: Order
) -> None:
    lesson = next(le for le in service.ordered_lessons(course) if le.id == order.lesson_id)
    seat.activity = f"écriture de « {lesson.title} »"
    if lesson.blocks is None:
        await _step(session, seat, ai, lesson)
        return
    error = await jobs.write_lesson(
        session, ai, lesson, seat.user_id, force=True, remark=order.remark
    )
    _noted(session, seat, lesson, error)
