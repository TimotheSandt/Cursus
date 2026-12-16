"""Routes HTTP des cours, leçons et réglages."""

from collections.abc import Callable
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from app.ai.base import Provider
from app.ai.routes import get_provider
from app.auth.routes import UserDep
from app.courses import jobs, service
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
from app.db import get_session, get_session_factory
from app.models import Course, Lesson, User

router = APIRouter(prefix="/api")

SessionDep = Annotated[Session, Depends(get_session)]
ProviderDep = Annotated[Provider, Depends(get_provider)]
FactoryDep = Annotated[Callable[[], Session], Depends(get_session_factory)]

INTERRUPTED = "Génération interrompue (redémarrage du serveur) : relance-la."


def _status(course: Course) -> tuple[str, str | None]:
    """État affiché : un plan « planning » qui ne tourne plus a été interrompu."""
    if course.status == "planning" and course.id not in jobs.jobs.courses:
        return "failed", INTERRUPTED
    return course.status, course.error


def _summary(course: Course) -> CourseSummary:
    lessons = service.ordered_lessons(course)
    next_lesson = next((le for le in lessons if le.completed_at is None), None)
    status, error = _status(course)
    return CourseSummary(
        id=course.id,
        title=course.title,
        topic=course.topic,
        level=course.level,
        level_end=service.level_end(course),
        description=course.description,
        created_at=course.created_at,
        status=status,
        error=error,
        full_generation=course.full_generation,
        generating=status == "ready" and course.id in jobs.jobs.courses,
        lessons_total=len(lessons),
        lessons_generated=sum(1 for le in lessons if le.blocks is not None),
        lessons_completed=sum(1 for le in lessons if le.completed_at is not None),
        next_lesson_id=next_lesson.id if next_lesson else None,
    )


def _lesson_summary(lesson: Lesson) -> LessonSummary:
    return LessonSummary(
        id=lesson.id,
        kind=lesson.kind,
        title=lesson.title,
        summary=lesson.summary,
        generated=lesson.blocks is not None,
        generating=jobs.jobs.lesson_running(lesson.id),
        generation_error=lesson.generation_error,
        completed=lesson.completed_at is not None,
        locked=service.is_locked(lesson),
        score_correct=lesson.score_correct,
        score_total=lesson.score_total,
        passed=service.passed(lesson),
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
                level=m.level,
                objectives=m.objectives,
                lessons=[_lesson_summary(le) for le in m.lessons],
            )
            for m in course.modules
        ],
    )


def _lesson_out(lesson: Lesson) -> LessonOut:
    course = lesson.module.course
    lessons = service.ordered_lessons(course)
    index = [le.id for le in lessons].index(lesson.id)
    locked = service.is_locked(lesson)
    return LessonOut(
        id=lesson.id,
        course_id=course.id,
        course_title=course.title,
        module_title=lesson.module.title,
        kind=lesson.kind,
        title=lesson.title,
        summary=lesson.summary,
        blocks=None if locked else lesson.blocks,
        generating=jobs.jobs.lesson_running(lesson.id),
        generation_error=lesson.generation_error,
        locked=locked,
        sources=lesson.sources or [],
        completed=lesson.completed_at is not None,
        score_correct=lesson.score_correct,
        score_total=lesson.score_total,
        passed=service.passed(lesson),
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
def create_course(
    body: CourseCreate,
    user: UserDep,
    session: SessionDep,
    provider: ProviderDep,
    factory: FactoryDep,
    background: BackgroundTasks,
) -> CourseOut:
    """Crée le cours et lance la génération du plan en arrière-plan (suivi : GET du cours)."""
    try:
        course = service.new_course(
            session,
            provider.name,
            user.id,
            body.topic.strip(),
            body.level,
            body.level_end or body.level,
            body.document_ids,
            body.generate_all,
        )
    except LookupError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    jobs.jobs.courses.add(course.id)
    background.add_task(jobs.run_plan, factory, provider, course.id, user.id)
    return _course_out(course)


@router.post("/courses/{course_id}/generate", response_model=CourseOut, status_code=202)
def generate_course(
    course_id: int,
    user: UserDep,
    session: SessionDep,
    provider: ProviderDep,
    factory: FactoryDep,
    background: BackgroundTasks,
) -> CourseOut:
    """Génère tout ce qui manque ; reprend après une erreur. Plan raté : relance le plan."""
    course = _get_course_or_404(session, user, course_id)
    if course.id in jobs.jobs.courses:
        raise HTTPException(status_code=409, detail="Une génération est déjà en cours.")
    course.error = None
    if course.status != "ready":
        # Plan raté ou interrompu : on le relance, avec le choix fait à la création.
        course.status = "planning"
        session.commit()
        jobs.jobs.courses.add(course.id)
        background.add_task(jobs.run_plan, factory, provider, course.id, user.id)
    else:
        course.full_generation = True
        session.commit()
        jobs.jobs.courses.add(course.id)
        background.add_task(jobs.run_full, factory, provider, course.id, user.id)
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


@router.post("/lessons/{lesson_id}/generate", response_model=LessonOut)
def generate_lesson(
    lesson_id: int,
    user: UserDep,
    session: SessionDep,
    provider: ProviderDep,
    factory: FactoryDep,
    background: BackgroundTasks,
    response: Response,
    force: bool = False,
) -> LessonOut:
    """Lance la génération d'une leçon en arrière-plan (202) ; suivi : GET de la leçon.

    Une leçon déjà générée est renvoyée telle quelle (200), sauf avec `force=true`. Une
    génération déjà en cours n'est pas relancée (double clic, deux onglets).
    """
    lesson = _get_lesson_or_404(session, user, lesson_id)
    if service.is_locked(lesson):
        raise HTTPException(status_code=409, detail="Termine d'abord les leçons et les tests.")
    if lesson.blocks is not None and not force:
        return _lesson_out(lesson)
    response.status_code = 202
    if not jobs.jobs.lesson_running(lesson.id):
        lesson.generation_error = None
        session.commit()
        jobs.jobs.start_lesson(lesson.id)
        background.add_task(jobs.run_lesson, factory, provider, lesson.id, user.id, force)
    return _lesson_out(lesson)


@router.post("/lessons/{lesson_id}/progress", response_model=LessonOut)
def record_progress(
    lesson_id: int, body: ProgressIn, user: UserDep, session: SessionDep
) -> LessonOut:
    if body.correct > body.total:
        raise HTTPException(status_code=422, detail="correct ne peut pas dépasser total")
    lesson = _get_lesson_or_404(session, user, lesson_id)
    if service.is_locked(lesson):
        raise HTTPException(status_code=409, detail="Termine d'abord les leçons et les tests.")
    if lesson.blocks is None:
        raise HTTPException(status_code=409, detail="La leçon n'a pas encore été générée")
    if body.total != exercise_count(lesson.blocks):
        raise HTTPException(
            status_code=422, detail="total doit être le nombre d'exercices de la leçon"
        )
    service.record_progress(session, lesson, body.correct, body.total)
    return _lesson_out(lesson)
