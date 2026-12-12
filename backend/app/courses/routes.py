"""Routes HTTP des cours, leçons et réglages."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from app.ai.base import AIError, Provider
from app.ai.routes import ai_failure, get_provider
from app.auth.routes import UserDep
from app.courses import service
from app.courses.blocks import exercise_count
from app.courses.schemas import (
    CourseCreate,
    CourseOut,
    CourseSummary,
    DocumentRef,
    LessonOut,
    LessonSummary,
    ModuleOut,
    ProgressIn,
)
from app.db import get_session
from app.models import Course, Lesson, User

router = APIRouter(prefix="/api")

SessionDep = Annotated[Session, Depends(get_session)]
ProviderDep = Annotated[Provider, Depends(get_provider)]


def _summary(course: Course) -> CourseSummary:
    lessons = service.ordered_lessons(course)
    next_lesson = next((le for le in lessons if le.completed_at is None), None)
    return CourseSummary(
        id=course.id,
        title=course.title,
        topic=course.topic,
        level=course.level,
        description=course.description,
        created_at=course.created_at,
        lessons_total=len(lessons),
        lessons_completed=sum(1 for le in lessons if le.completed_at is not None),
        next_lesson_id=next_lesson.id if next_lesson else None,
    )


def _course_out(course: Course) -> CourseOut:
    return CourseOut(
        **_summary(course).model_dump(),
        provider=course.provider,
        documents=[DocumentRef(id=d.id, filename=d.filename) for d in course.documents],
        modules=[
            ModuleOut(
                id=m.id,
                title=m.title,
                objectives=m.objectives,
                lessons=[
                    LessonSummary(
                        id=le.id,
                        title=le.title,
                        summary=le.summary,
                        generated=le.blocks is not None,
                        completed=le.completed_at is not None,
                    )
                    for le in m.lessons
                ],
            )
            for m in course.modules
        ],
    )


def _lesson_out(lesson: Lesson) -> LessonOut:
    course = lesson.module.course
    lessons = service.ordered_lessons(course)
    index = [le.id for le in lessons].index(lesson.id)
    return LessonOut(
        id=lesson.id,
        course_id=course.id,
        course_title=course.title,
        module_title=lesson.module.title,
        title=lesson.title,
        summary=lesson.summary,
        blocks=lesson.blocks,
        sources=lesson.sources or [],
        completed=lesson.completed_at is not None,
        score_correct=lesson.score_correct,
        score_total=lesson.score_total,
        previous_lesson_id=lessons[index - 1].id if index > 0 else None,
        next_lesson_id=lessons[index + 1].id if index + 1 < len(lessons) else None,
    )


def _get_course_or_404(session: Session, user: User, course_id: int) -> Course:
    course = service.get_course(session, user.id, course_id)
    if course is None:
        raise HTTPException(status_code=404, detail="Cours introuvable")
    return course


def _get_lesson_or_404(session: Session, user: User, lesson_id: int) -> Lesson:
    lesson = service.get_lesson(session, user.id, lesson_id)
    if lesson is None:
        raise HTTPException(status_code=404, detail="Leçon introuvable")
    return lesson


@router.get("/courses", response_model=list[CourseSummary])
def list_courses(user: UserDep, session: SessionDep) -> list[CourseSummary]:
    return [_summary(c) for c in service.list_courses(session, user.id)]


@router.post("/courses", response_model=CourseOut, status_code=201)
async def create_course(
    body: CourseCreate, user: UserDep, session: SessionDep, provider: ProviderDep
) -> CourseOut:
    try:
        course = await service.create_course(
            session, provider, user.id, body.topic.strip(), body.level, body.document_ids
        )
    except LookupError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except AIError as exc:
        raise ai_failure(exc, provider, user, "création de cours") from exc
    return _course_out(course)


@router.get("/courses/{course_id}", response_model=CourseOut)
def get_course(course_id: int, user: UserDep, session: SessionDep) -> CourseOut:
    return _course_out(_get_course_or_404(session, user, course_id))


@router.delete("/courses/{course_id}", status_code=204)
def delete_course(course_id: int, user: UserDep, session: SessionDep) -> Response:
    session.delete(_get_course_or_404(session, user, course_id))
    session.commit()
    return Response(status_code=204)


@router.get("/lessons/{lesson_id}", response_model=LessonOut)
def get_lesson(lesson_id: int, user: UserDep, session: SessionDep) -> LessonOut:
    return _lesson_out(_get_lesson_or_404(session, user, lesson_id))


class _LessonLocks:
    """Un verrou par leçon en cours de génération, supprimé quand plus personne ne l'attend.

    Valable pour un seul processus (un worker uvicorn), ce qui est le cas du déploiement.
    """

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


_generation_locks = _LessonLocks()


@router.post("/lessons/{lesson_id}/generate", response_model=LessonOut)
async def generate_lesson(
    lesson_id: int,
    user: UserDep,
    session: SessionDep,
    provider: ProviderDep,
    force: bool = False,
) -> LessonOut:
    """Génère le contenu d'une leçon.

    Une leçon déjà générée est renvoyée telle quelle, sauf avec `force=true`. Un verrou par
    leçon évite deux générations simultanées (double clic, deux onglets) : la seconde requête
    attend la première et renvoie son résultat.
    """
    lesson = _get_lesson_or_404(session, user, lesson_id)
    async with _generation_locks.hold(lesson_id):
        session.refresh(lesson)
        if lesson.blocks is not None and not force:
            return _lesson_out(lesson)
        try:
            await service.generate_lesson(session, provider, lesson)
        except AIError as exc:
            raise ai_failure(exc, provider, user, "génération de leçon") from exc
    return _lesson_out(lesson)


@router.post("/lessons/{lesson_id}/progress", response_model=LessonOut)
def record_progress(
    lesson_id: int, body: ProgressIn, user: UserDep, session: SessionDep
) -> LessonOut:
    if body.correct > body.total:
        raise HTTPException(status_code=422, detail="correct ne peut pas dépasser total")
    lesson = _get_lesson_or_404(session, user, lesson_id)
    if lesson.blocks is None:
        raise HTTPException(status_code=409, detail="La leçon n'a pas encore été générée")
    if body.total != exercise_count(lesson.blocks):
        raise HTTPException(
            status_code=422, detail="total doit être le nombre d'exercices de la leçon"
        )
    service.record_progress(session, lesson, body.correct, body.total)
    return _lesson_out(lesson)
