"""Routes HTTP des cours, leçons et réglages."""

from collections.abc import Callable
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from app.ai.roles import AISet
from app.ai.routes import get_ai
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
AIDep = Annotated[AISet, Depends(get_ai)]
FactoryDep = Annotated[Callable[[], Session], Depends(get_session_factory)]

INTERRUPTED = "Génération interrompue (redémarrage du serveur) : relance-la."


def _status(course: Course) -> tuple[str, str | None]:
    """État affiché : un plan « planning » qui ne tourne plus a été interrompu."""
    if course.status == "planning" and course.id not in jobs.jobs.courses:
        return "failed", INTERRUPTED
    return course.status, course.error


def _summary(course: Course, role: str, progress: service.Progress) -> CourseSummary:
    lessons = service.ordered_lessons(course)
    next_lesson = next(
        (le for le in lessons if le.id not in progress and not service.is_locked(le, progress)),
        None,
    )
    status, error = _status(course)
    return CourseSummary(
        id=course.id,
        role=role,
        visibility=course.visibility,
        title=course.title,
        topic=course.topic,
        level=course.level,
        level_end=service.level_end(course),
        description=course.description,
        created_at=course.created_at,
        status=status,
        error=error if role == "owner" else None,
        full_generation=course.full_generation,
        generating=status == "ready" and course.id in jobs.jobs.courses,
        lessons_total=len(lessons),
        lessons_generated=sum(1 for le in lessons if le.blocks is not None),
        lessons_completed=sum(1 for le in lessons if le.id in progress),
        next_lesson_id=next_lesson.id if next_lesson else None,
    )


def _lesson_summary(lesson: Lesson, progress: service.Progress) -> LessonSummary:
    done = progress.get(lesson.id)
    return LessonSummary(
        id=lesson.id,
        kind=lesson.kind,
        title=lesson.title,
        summary=lesson.summary,
        generated=lesson.blocks is not None,
        generating=jobs.jobs.lesson_running(lesson.id),
        generation_error=lesson.generation_error,
        completed=done is not None,
        locked=service.is_locked(lesson, progress),
        score_correct=done.score_correct if done else None,
        score_total=done.score_total if done else None,
        passed=service.passed(lesson, progress),
    )


def course_out(session: Session, course: Course, user: User) -> CourseOut:
    role = service.role(session, course, user.id)
    progress = service.progress_of(session, user.id, course)
    return CourseOut(
        **_summary(course, role, progress).model_dump(),
        provider=course.provider,
        documents=[DocumentRef(id=d.id, filename=d.filename) for d in course.documents],
        modules=[
            ModuleOut(
                id=m.id,
                title=m.title,
                level=m.level,
                objectives=m.objectives,
                lessons=[_lesson_summary(le, progress) for le in m.lessons],
            )
            for m in course.modules
        ],
    )


def summary(session: Session, course: Course, user: User) -> CourseSummary:
    role = service.role(session, course, user.id)
    return _summary(course, role, service.progress_of(session, user.id, course))


def _lesson_out(session: Session, lesson: Lesson, user: User) -> LessonOut:
    course = lesson.module.course
    progress = service.progress_of(session, user.id, course)
    done = progress.get(lesson.id)
    lessons = service.ordered_lessons(course)
    index = [le.id for le in lessons].index(lesson.id)
    locked = service.is_locked(lesson, progress)
    role = service.role(session, course, user.id)
    owner = role == "owner"
    return LessonOut(
        id=lesson.id,
        role=role,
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
        generated_by=lesson.generated_by,
        # La relecture est un outil de l'auteur : les lecteurs ne la voient pas.
        review=lesson.review if owner and not locked else None,
        reviewed_by=lesson.reviewed_by if owner else None,
        review_error=lesson.review_error if owner else None,
        reviewing=owner and lesson.id in jobs.jobs.reviews,
        completed=done is not None,
        score_correct=done.score_correct if done else None,
        score_total=done.score_total if done else None,
        passed=service.passed(lesson, progress),
        previous_lesson_id=lessons[index - 1].id if index > 0 else None,
        next_lesson_id=lessons[index + 1].id if index + 1 < len(lessons) else None,
    )


def get_course_or_404(session: Session, user: User, course_id: int) -> Course:
    course = service.get_course(session, user.id, course_id)
    if course is None:
        raise HTTPException(status_code=404, detail="Cours introuvable")
    return course


def owned_course_or_404(session: Session, user: User, course_id: int) -> Course:
    """Cours de l'auteur ; un lecteur reçoit 403 (il voit le cours, sans le modifier)."""
    course = get_course_or_404(session, user, course_id)
    if course.user_id != user.id:
        raise HTTPException(status_code=403, detail="Seul l'auteur du cours peut faire ça.")
    return course


def _owned_course(course_id: int, user: UserDep, session: SessionDep) -> Course:
    return owned_course_or_404(session, user, course_id)


# À placer AVANT AIDep : le 403 d'un lecteur passe avant la recherche de son IA (sinon
# un lecteur sans IA recevrait « Aucun fournisseur configuré » au lieu du vrai refus).
OwnedCourseDep = Annotated[Course, Depends(_owned_course)]


def _get_lesson_or_404(session: Session, user: User, lesson_id: int) -> Lesson:
    lesson = service.get_lesson(session, user.id, lesson_id)
    if lesson is None:
        raise HTTPException(status_code=404, detail="Leçon introuvable")
    return lesson


@router.get("/courses", response_model=list[CourseSummary])
def list_courses(user: UserDep, session: SessionDep) -> list[CourseSummary]:
    return [summary(session, c, user) for c in service.list_courses(session, user.id)]


@router.post("/courses", response_model=CourseOut, status_code=201)
def create_course(
    body: CourseCreate,
    user: UserDep,
    session: SessionDep,
    ai: AIDep,
    factory: FactoryDep,
    background: BackgroundTasks,
) -> CourseOut:
    """Crée le cours et lance la génération du plan en arrière-plan (suivi : GET du cours)."""
    try:
        course = service.new_course(
            session,
            ai.main.name,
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
    background.add_task(jobs.run_plan, factory, ai, course.id, user.id)
    return course_out(session, course, user)


@router.post("/courses/{course_id}/generate", response_model=CourseOut, status_code=202)
def generate_course(
    course: OwnedCourseDep,
    user: UserDep,
    session: SessionDep,
    ai: AIDep,
    factory: FactoryDep,
    background: BackgroundTasks,
) -> CourseOut:
    """Génère tout ce qui manque ; reprend après une erreur. Plan raté : relance le plan."""
    if course.id in jobs.jobs.courses:
        raise HTTPException(status_code=409, detail="Une génération est déjà en cours.")
    course.error = None
    if course.status != "ready":
        # Plan raté ou interrompu : on le relance, avec le choix fait à la création.
        course.status = "planning"
        session.commit()
        jobs.jobs.courses.add(course.id)
        background.add_task(jobs.run_plan, factory, ai, course.id, user.id)
    else:
        course.full_generation = True
        session.commit()
        jobs.jobs.courses.add(course.id)
        background.add_task(jobs.run_full, factory, ai, course.id, user.id)
    return course_out(session, course, user)


@router.get("/courses/{course_id}", response_model=CourseOut)
def get_course(course_id: int, user: UserDep, session: SessionDep) -> CourseOut:
    return course_out(session, get_course_or_404(session, user, course_id), user)


@router.delete("/courses/{course_id}", status_code=204)
def delete_course(course_id: int, user: UserDep, session: SessionDep) -> Response:
    session.delete(owned_course_or_404(session, user, course_id))
    session.commit()
    return Response(status_code=204)


@router.get("/lessons/{lesson_id}", response_model=LessonOut)
def get_lesson(lesson_id: int, user: UserDep, session: SessionDep) -> LessonOut:
    return _lesson_out(session, _get_lesson_or_404(session, user, lesson_id), user)


def _writable_lesson(lesson_id: int, user: UserDep, session: SessionDep) -> Lesson:
    """Leçon que le compte peut faire écrire (vérifié avant de chercher son IA)."""
    lesson = _get_lesson_or_404(session, user, lesson_id)
    course = lesson.module.course
    if course.user_id != user.id:
        raise HTTPException(
            status_code=403, detail="Seul l'auteur du cours peut faire écrire ses leçons."
        )
    if service.is_locked(lesson, service.progress_of(session, user.id, course)):
        raise HTTPException(status_code=409, detail="Termine d'abord les leçons et les tests.")
    return lesson


@router.post("/lessons/{lesson_id}/generate", response_model=LessonOut)
def generate_lesson(
    lesson: Annotated[Lesson, Depends(_writable_lesson)],
    user: UserDep,
    session: SessionDep,
    ai: AIDep,
    factory: FactoryDep,
    background: BackgroundTasks,
    response: Response,
    force: bool = False,
    apply_review: bool = False,
) -> LessonOut:
    """Lance la génération d'une leçon en arrière-plan (202) ; suivi : GET de la leçon.

    Une leçon déjà générée est renvoyée telle quelle (200), sauf avec `force=true`. Une
    génération déjà en cours n'est pas relancée (double clic, deux onglets).
    `apply_review=true` : réécriture qui tient compte de la dernière relecture.
    """
    if apply_review:
        if lesson.review is None:
            raise HTTPException(status_code=409, detail="Cette leçon n'a pas encore été relue.")
        force = True
    if lesson.blocks is not None and not force:
        return _lesson_out(session, lesson, user)
    if lesson.module.course.visibility == "public":
        # Le contenu public a été vérifié avant publication : le réécrire le contournerait.
        raise HTTPException(
            status_code=409,
            detail="Ce cours est dans le catalogue public : retire-le du catalogue pour "
            "réécrire une leçon.",
        )
    response.status_code = 202
    if not jobs.jobs.lesson_running(lesson.id):
        lesson.generation_error = None
        session.commit()
        jobs.jobs.start_lesson(lesson.id)
        background.add_task(jobs.run_lesson, factory, ai, lesson.id, user.id, force, apply_review)
    return _lesson_out(session, lesson, user)


@router.post("/lessons/{lesson_id}/review", response_model=LessonOut, status_code=202)
def review_lesson(
    lesson: Annotated[Lesson, Depends(_writable_lesson)],
    user: UserDep,
    session: SessionDep,
    ai: AIDep,
    factory: FactoryDep,
    background: BackgroundTasks,
) -> LessonOut:
    """Fait relire la leçon par l'IA de revue, en arrière-plan ; suivi : GET de la leçon."""
    if lesson.blocks is None:
        raise HTTPException(status_code=409, detail="La leçon n'a pas encore été générée")
    if ai.review is None:
        raise HTTPException(
            status_code=422, detail="Choisis d'abord une IA de revue dans Réglages."
        )
    if jobs.jobs.lesson_running(lesson.id):
        raise HTTPException(status_code=409, detail="La leçon est en cours d'écriture.")
    if lesson.id not in jobs.jobs.reviews:
        lesson.review_error = None
        session.commit()
        jobs.jobs.reviews.add(lesson.id)
        background.add_task(jobs.run_review, factory, ai, lesson.id, user.id)
    return _lesson_out(session, lesson, user)


@router.post("/lessons/{lesson_id}/progress", response_model=LessonOut)
def record_progress(
    lesson_id: int, body: ProgressIn, user: UserDep, session: SessionDep
) -> LessonOut:
    if body.correct > body.total:
        raise HTTPException(status_code=422, detail="correct ne peut pas dépasser total")
    lesson = _get_lesson_or_404(session, user, lesson_id)
    progress = service.progress_of(session, user.id, lesson.module.course)
    if service.is_locked(lesson, progress):
        raise HTTPException(status_code=409, detail="Termine d'abord les leçons et les tests.")
    if lesson.blocks is None:
        raise HTTPException(status_code=409, detail="La leçon n'a pas encore été générée")
    if body.total != exercise_count(lesson.blocks):
        raise HTTPException(
            status_code=422, detail="total doit être le nombre d'exercices de la leçon"
        )
    service.record_progress(session, user.id, lesson, body.correct, body.total)
    return _lesson_out(session, lesson, user)
