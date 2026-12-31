"""Routes HTTP des cours, leçons et réglages."""

from collections.abc import Callable
from typing import Annotated, Any

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Response
from pydantic import BaseModel, StringConstraints
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai import pool
from app.ai.base import AIError, Provider
from app.ai.roles import AISet
from app.ai.routes import (
    AccountAIDep,
    SettingsDep,
    ai_failure,
    check_course_options,
    course_ai,
    get_ai,
    require_ai,
    require_provider,
)
from app.auth.routes import UserDep
from app.config import Settings
from app.courses import (
    coauthors,
    framing,
    grading,
    ideas,
    jobs,
    regenerate,
    saved_ideas,
    service,
    sources,
)
from app.courses.blocks import OpenAnswerBlock, exercise_count
from app.courses.classify import Domain, clean_discipline
from app.courses.schemas import (
    CourseCreate,
    CourseOut,
    CourseReorient,
    CourseSourceOut,
    CourseSourcesOut,
    CourseSummary,
    CourseUnlockIn,
    DocumentRef,
    LessonOut,
    LessonPaperOut,
    LessonSummary,
    LevelOut,
    ModuleOut,
    PaperOut,
    ProgressIn,
    SourceLesson,
)
from app.db import get_session, get_session_factory
from app.learning import service as learning
from app.learning.schemas import NotionState
from app.models import Course, CourseLevel, Lesson, Mistake, Paper, User
from app.papers import service as papers
from app.papers.client import PaperSearchError
from app.profile import service as profile
from app.profile.routes import adaptation_out, suggestion_updating
from app.usage import meter

router = APIRouter(prefix="/api")

SessionDep = Annotated[Session, Depends(get_session)]
AIDep = Annotated[AISet, Depends(get_ai)]
# Pour une route qui ne passe jamais par l'IA d'un autre auteur : 503 sans IA à soi.
RequiredAIDep = Annotated[AISet, Depends(require_ai)]
ProviderDep = Annotated[Provider, Depends(require_provider)]
FactoryDep = Annotated[Callable[[], Session], Depends(get_session_factory)]

LOCKED = "Termine d'abord les leçons et les tests du niveau."
INTERRUPTED_CLAUDE = (
    "Écriture interrompue (redémarrage du serveur) : relance-la depuis ton app d'IA."
)
BY_CLAUDE = (
    "Ce cours s'écrit depuis ton app d'IA : demande-lui la suite, ou choisis une autre IA sur la "
    "page du cours."
)
INTERRUPTED = "Génération interrompue (redémarrage du serveur) : relance-la."


def _status(course: Course) -> tuple[str, str | None]:
    """État affiché : un plan « planning » qui ne tourne plus a été interrompu."""
    if course.status == "planning" and course.id not in jobs.jobs.courses:
        if service.is_claude(course):
            return "waiting", INTERRUPTED_CLAUDE
        return "failed", INTERRUPTED
    return course.status, course.error


def _level_status(level: CourseLevel) -> tuple[str, str | None]:
    """Un plan de niveau « planning » qui ne tourne plus a été interrompu."""
    if (
        level.status == "planning"
        and service.is_claude(level.course)
        and level.id not in jobs.jobs.levels
    ):
        # L'app planifie un niveau à la fois : les autres attendent leur tour.
        return service.TODO, None
    if level.status == "planning" and level.course_id not in jobs.jobs.courses:
        return "failed", INTERRUPTED
    return level.status, level.error


def _summary(course: Course, role: str, progress: service.Progress) -> CourseSummary:
    # Le cours lui-même : la partie « pour aller plus loin » (facultative) ne compte pas.
    core = service.core_levels(course)
    lessons = [le for lv in core for le in service.level_lessons(lv)]
    next_lesson = service.course_next_lesson(course, progress)
    followed = service.followed_levels(course, progress)
    steps = [le for lv in followed for le in service.level_lessons(lv)]
    status, error = _status(course)
    return CourseSummary(
        id=course.id,
        role=role,
        visibility=course.visibility,
        title=course.title,
        topic=course.topic,
        format=course.format,
        level=course.level,
        level_auto=course.level_auto,
        level_end=service.level_end(course),
        description=course.description,
        domain=course.domain,
        discipline=course.discipline,
        created_at=course.created_at,
        status=status,
        error=error if service.can_write(role) else None,
        claude_app=service.is_claude(course),
        full_generation=course.full_generation,
        use_papers=course.use_papers,
        generating=status == "ready" and course.id in jobs.jobs.courses,
        lessons_total=len(lessons),
        lessons_generated=sum(1 for le in lessons if le.blocks is not None),
        lessons_completed=sum(1 for le in lessons if le.id in progress),
        levels_total=len(followed),
        levels_validated=sum(
            1 for lv in followed if service.validated_by(lv, progress) is not None
        ),
        steps_total=len(steps),
        steps_completed=sum(1 for le in steps if le.id in progress),
        paths=[list(p) for p in service.full_routes(course)],
        chosen_path=list(service.chosen_path(course, progress)),
        path_choice=service.path_choice(course, progress),
        next_lesson_id=next_lesson.id if next_lesson else None,
        unlocked=progress.unlocked,
    )


def _lesson_summary(lesson: Lesson, progress: service.Progress) -> LessonSummary:
    done = progress.get(lesson.id)
    reason = service.lock_reason(lesson, progress)
    return LessonSummary(
        id=lesson.id,
        kind=lesson.kind,
        title=lesson.title,
        summary=lesson.summary,
        generated=lesson.blocks is not None,
        generating=jobs.jobs.lesson_running(lesson.id),
        generation_error=lesson.generation_error,
        stopped=lesson.generation_error == jobs.STOPPED,
        completed=done is not None,
        updated=service.updated_since(lesson, done),
        locked=reason is not None,
        lock_reason=reason,
        score_correct=done.score_correct if done else None,
        score_total=done.score_total if done else None,
        passed=service.passed(lesson, progress),
        notions=learning.lesson_notions(lesson, service.lesson_level(lesson)),
    )


def paper_out(paper: Paper) -> PaperOut:
    return PaperOut(
        id=paper.id,
        source=paper.source,
        title=paper.title,
        authors=paper.authors,
        year=paper.year,
        abstract=paper.abstract,
        url=paper.url,
        pdf_url=paper.pdf_url,
        venue=paper.venue,
        citations=paper.citations,
        is_review=paper.is_review,
    )


def course_out(session: Session, course: Course, user: User) -> CourseOut:
    role = service.role(session, course, user.id)
    progress = service.progress_of(session, user.id, course)
    mastery = learning.course_mastery(session, user.id, course, progress)
    seen = regenerate.seen_parts(course, user.id)
    return CourseOut(
        **_summary(course, role, progress).model_dump(),
        provider=course.provider,
        stopped=jobs.jobs.stop_notes.get(course.id) if service.can_write(role) else None,
        documents=[DocumentRef(id=d.id, filename=d.filename) for d in course.documents],
        brief=course.brief,
        papers=[paper_out(cp.paper) for cp in course.papers],
        levels=[_level_out(lv, role, progress, mastery[lv.id], seen) for lv in course.levels],
        author_steps_left=service.author_steps_left(course, progress) if role == "owner" else None,
        removed_reason=course.removed_reason if role == "owner" else None,
    )


def _level_out(
    level: CourseLevel,
    role: str,
    progress: service.Progress,
    mastery: list[NotionState],
    seen: set[int],
) -> LevelOut:
    lessons = service.level_lessons(level)
    status, error = _level_status(level)
    by = service.validated_by(level, progress)
    following = service.next_lesson(lessons, progress)

    def first(kind: str) -> int | None:
        return next((le.id for le in lessons if le.kind == kind), None)

    return LevelOut(
        id=level.id,
        position=level.position,
        level=level.level,
        part=level.part,
        path=level.path,
        title=level.title,
        description=level.description,
        notions=level.notions,
        status=status,
        error=error if service.can_write(role) else None,
        generating=level.id in jobs.jobs.levels,
        lessons_total=len(lessons),
        lessons_generated=sum(1 for le in lessons if le.blocks is not None),
        lessons_completed=sum(1 for le in lessons if le.id in progress),
        validated=by is not None,
        validated_by=by,
        recap_lesson_id=first("recap"),
        exam_lesson_id=first("exam"),
        next_lesson_id=following.id if following else None,
        mastery=mastery,
        already_seen=service.already_seen(level, progress, seen),
        chosen_branch=service.chosen_branch(level, progress),
        modules=[
            ModuleOut(
                id=m.id,
                kind=m.kind,
                branch=m.branch,
                detail=m.detail,
                difficulty=learning.module_difficulty(m),
                title=m.title,
                level=m.level,
                objectives=m.objectives,
                lessons=[_lesson_summary(le, progress) for le in m.lessons],
            )
            for m in level.modules
        ],
    )


def summary(session: Session, course: Course, user: User) -> CourseSummary:
    role = service.role(session, course, user.id)
    return _summary(course, role, service.progress_of(session, user.id, course))


def _lesson_out(session: Session, lesson: Lesson, user: User) -> LessonOut:
    course = lesson.module.course
    progress = service.progress_of(session, user.id, course)
    done = progress.get(lesson.id)
    step = service.lesson_level(lesson)
    # Parcours qui se sépare : on reste sur la route de cette étape (à une séparation, l'élève
    # choisit son chemin sur la page du cours).
    here = service.path_of(step)
    lessons = [
        le
        for le in service.path_lessons(course)
        if service.leads_to(service.path_of(service.lesson_level(le)), here)
    ]
    if lesson.kind == "recap":
        # Résumé express : à part du parcours ; ensuite, l'examen du niveau, directement.
        exam = next((le for le in service.level_lessons(step) if le.kind == "exam"), None)
        previous_id, next_id = None, exam.id if exam else None
    else:
        index = [le.id for le in lessons].index(lesson.id)
        previous_id = lessons[index - 1].id if index > 0 else None
        next_id = lessons[index + 1].id if index + 1 < len(lessons) else None
    reason = service.lock_reason(lesson, progress)
    locked = reason is not None
    role = service.role(session, course, user.id)
    owner = service.can_write(role)
    return LessonOut(
        id=lesson.id,
        role=role,
        course_id=course.id,
        course_title=course.title,
        level_id=step.id,
        level_title=step.title,
        level=step.level,
        module_title=lesson.module.title,
        kind=lesson.kind,
        title=lesson.title,
        summary=lesson.summary,
        blocks=None if locked else lesson.blocks,
        claude_app=service.is_claude(course),
        updating=owner and suggestion_updating(session, user.id, lesson.id),
        generating=jobs.jobs.lesson_running(lesson.id),
        generation_error=lesson.generation_error,
        stopped=lesson.generation_error == jobs.STOPPED,
        locked=locked,
        lock_reason=reason,
        sources=lesson.sources or [],
        generated_by=lesson.generated_by,
        written_by=_written_by(session, course, lesson),
        # La relecture est un outil de l'auteur : les lecteurs ne la voient pas.
        review=lesson.review if owner and not locked else None,
        reviewed_by=lesson.reviewed_by if owner else None,
        review_error=lesson.review_error if owner else None,
        review_rewrites=lesson.review_rewrites if owner else 0,
        reviewing=owner and jobs.jobs.review_running(lesson.id),
        papers=[
            LessonPaperOut(**paper_out(lp.paper).model_dump(), reason=lp.reason, cited=lp.cited)
            for lp in lesson.papers
        ],
        completed=done is not None,
        updated=service.updated_since(lesson, done),
        score_correct=done.score_correct if done else None,
        score_total=done.score_total if done else None,
        passed=service.passed(lesson, progress),
        previous_lesson_id=previous_id,
        next_lesson_id=next_id,
        choose_path=next_id is None and bool(service.next_paths(service.paths_of(course), here)),
        # Test raté : on peut refaire la section depuis sa première leçon, ou retenter.
        section_first_lesson_id=next(
            (le.id for le in lesson.module.lessons if le.kind == "lesson"), None
        )
        if lesson.kind == "test"
        else None,
        adaptation=None
        if locked
        else adaptation_out(user.id, profile.adaptation_of(session, user.id, lesson.id)),
        notions=learning.lesson_notions(lesson, step),
        module_steps=[_lesson_summary(le, progress) for le in lesson.module.lessons],
    )


def _written_by(session: Session, course: Course, lesson: Lesson) -> str | None:
    if lesson.written_by_id is None or not coauthors.is_coauthored(session, course):
        return None
    writer = session.get(User, lesson.written_by_id)
    return writer.username if writer is not None else None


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


def not_by_claude(course: Course) -> None:
    """Le serveur n'écrit pas un cours confié à l'app de l'élève : deux IA s'y mélangeraient."""
    if service.is_claude(course):
        raise HTTPException(status_code=409, detail=BY_CLAUDE)


def writable_course_or_404(session: Session, user: User, course_id: int) -> Course:
    """Cours que le compte fait écrire et modifie : créateur ou co-auteur (403 sinon)."""
    course = get_course_or_404(session, user, course_id)
    if not service.can_write(service.role(session, course, user.id)):
        raise HTTPException(status_code=403, detail="Seul un auteur du cours peut faire ça.")
    return course


def _owned_course(course_id: int, user: UserDep, session: SessionDep) -> Course:
    return owned_course_or_404(session, user, course_id)


def _writable_course(course_id: int, user: UserDep, session: SessionDep) -> Course:
    return writable_course_or_404(session, user, course_id)


# À placer AVANT AIDep : le 403 d'un lecteur passe avant la recherche de son IA (sinon
# un lecteur sans IA recevrait « Aucun fournisseur configuré » au lieu du vrai refus).
OwnedCourseDep = Annotated[Course, Depends(_owned_course)]
WritableCourseDep = Annotated[Course, Depends(_writable_course)]


def _ai_of(
    ai: AISet,
    course: Course,
    session: Session,
    settings: Settings,
    user: User,
    factory: Callable[[], Session],
) -> AISet:
    """IA du compte, remplacées par les paramètres avancés du cours (coûts suivis). Cours où des
    auteurs prêtent leur IA : à tour de rôle (coauthors)."""
    if coauthors.shares_ai(session, course.id):
        return coauthors.with_turns(ai, coauthors.Turns(settings, factory, course.id, user.id))
    require_ai(ai)
    try:
        return course_ai(ai, course.ai_options, session, settings, user, factory)
    except AIError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


def _get_lesson_or_404(session: Session, user: User, lesson_id: int) -> Lesson:
    lesson = service.get_lesson(session, user.id, lesson_id)
    if lesson is None:
        raise HTTPException(status_code=404, detail="Leçon introuvable")
    return lesson


@router.get("/courses", response_model=list[CourseSummary])
def list_courses(user: UserDep, session: SessionDep) -> list[CourseSummary]:
    return [summary(session, c, user) for c in service.list_courses(session, user.id)]


def ideas_provider(ai: AccountAIDep) -> Provider | None:
    """IA des idées de cours : l'économique, sinon la principale ; None sans IA (la liste de
    départ est alors proposée, sans erreur)."""
    return (ai.light or ai.main) if ai is not None else None


@router.get("/courses/ideas", response_model=ideas.IdeasOut)
async def course_ideas(
    user: UserDep,
    factory: FactoryDep,
    provider: Annotated[Provider | None, Depends(ideas_provider)],
    refresh: bool = False,
    domain: Domain | None = None,
    discipline: Annotated[str | None, Query(max_length=100)] = None,
) -> ideas.IdeasOut:
    """Idées de sujets d'après les cours du compte : 2 proches, 1 un peu à côté, 1 très à côté.
    Avec `domain` (venu de la carte du savoir) : idées de ce domaine, et de `discipline` si
    elle est donnée, qui ne dépendent pas des cours du compte."""
    if domain is not None:
        return await ideas.domain_ideas_for(
            factory, provider, user.id, domain, clean_discipline(discipline), refresh
        )
    return await ideas.ideas_for(factory, provider, user.id, refresh)


@router.post("/courses/framing", response_model=framing.FramingTurn)
async def frame_course(
    body: framing.FramingIn, user: UserDep, session: SessionDep, provider: ProviderDep
) -> framing.FramingTurn:
    """Un tour de la discussion de cadrage, avant la création (sans rien enregistrer).
    L'IA lit les documents et pages web choisis pour le cours."""
    if body.finish and not any(m.role == "user" for m in body.messages):
        # Sans aucune réponse de l'élève, le résumé ne reposerait que sur le sujet.
        raise HTTPException(
            status_code=422, detail="Réponds à au moins une question avant de terminer"
        )
    if body.messages and body.messages[-1].role != "user" and not body.finish:
        raise HTTPException(status_code=422, detail="Le dernier message doit venir de l'élève")
    try:
        docs = service.owned_documents(session, user.id, body.document_ids)
    except LookupError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    sources = service.framing_sources(session, docs)
    try:
        return await framing.turn(provider, body.topic, body, sources=sources)
    except AIError as exc:
        raise ai_failure(exc, provider, user, "cadrage du cours") from exc


def _busy(course: Course) -> bool:
    """Une génération (plan, cours, niveau, leçon) ou une relecture tourne sur le cours."""
    return course.id in jobs.jobs.courses or any(
        jobs.jobs.lesson_running(le.id) or jobs.jobs.review_running(le.id)
        for le in service.ordered_lessons(course)
    )


def _check_reorientable(course: Course) -> None:
    if course.visibility == "public":
        raise HTTPException(
            status_code=409,
            detail="Ce cours est dans le catalogue : régénère-le avant de le publier "
            "(ou retire-le d'abord du catalogue).",
        )


@router.post("/courses/{course_id}/reframe", response_model=framing.FramingTurn)
async def reframe_course(
    body: framing.ReframeIn,
    course: WritableCourseDep,
    user: UserDep,
    session: SessionDep,
    provider: ProviderDep,
) -> framing.FramingTurn:
    """Un tour de la discussion pour réorienter un cours qui ne plaît pas (rien n'est
    enregistré ; le nouveau plan se lance avec POST …/reorient)."""
    _check_reorientable(course)
    # C'est l'élève qui commence : il dit ce qui doit changer, l'IA répond.
    if not any(m.role == "user" for m in body.messages):
        raise HTTPException(status_code=422, detail="Dis d'abord ce que tu veux changer")
    if body.messages[-1].role != "user" and not body.finish:
        raise HTTPException(status_code=422, detail="Le dernier message doit venir de l'élève")
    current = service.outline_text(course) + (
        f"\n\nAttentes notées jusqu'ici :\n{course.brief}" if course.brief else ""
    )
    sources = service.framing_sources(session, course.documents, course)
    try:
        return await framing.turn(
            provider, course.topic, body, current, meter.of(course), sources=sources
        )
    except AIError as exc:
        raise ai_failure(exc, provider, user, "régénération du cours") from exc


@router.post("/courses/{course_id}/sources/check", response_model=list[regenerate.SourceCheck])
async def check_course_sources(course: WritableCourseDep) -> list[regenerate.SourceCheck]:
    """Relit les pages web du cours et dit lesquelles ont changé depuis leur import."""
    return await regenerate.check_sources(list(course.documents))


def prepare_reorient(session: Session, course: Course, user: User, body: CourseReorient) -> None:
    """Vérifie et enregistre la demande ; le nouveau plan reste à lancer."""
    _check_reorientable(course)
    if _busy(course):
        raise HTTPException(
            status_code=409,
            detail="Une génération ou une relecture est en cours : attends qu'elle finisse.",
        )
    level, end = service.level_bounds(course.format, body.level, body.level_end)
    docs = None
    if body.document_ids is not None:
        try:
            docs = service.owned_documents(session, user.id, body.document_ids, course)
        except LookupError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
    try:
        service.reorient(
            session,
            course,
            body.brief,
            level,
            end,
            body.generate_all,
            body.level_auto,
            body.keep,
            body.modernize,
            docs,
        )
    except service.ReorientRefused as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/courses/{course_id}/reorient", response_model=CourseOut, status_code=202)
def reorient_course(
    body: CourseReorient,
    course: WritableCourseDep,
    user: UserDep,
    session: SessionDep,
    ai: AIDep,
    settings: SettingsDep,
    factory: FactoryDep,
    background: BackgroundTasks,
) -> CourseOut:
    """Régénère le cours (nouvelles attentes, nouveautés de Cursus ou sources changées) : leçons
    et progressions sont remplacées, sauf les modules que l'IA choisit de garder si on le lui
    permet (`keep`), replacés tels quels dans le nouveau plan.

    Seulement avant la publication. Si le nouveau plan échoue, l'ancien contenu reste
    (« Relancer » refait le plan avec les nouvelles attentes)."""
    not_by_claude(course)
    ai = _ai_of(ai, course, session, settings, user, factory)
    prepare_reorient(session, course, user, body)
    jobs.jobs.courses.add(course.id)
    background.add_task(jobs.run_plan, factory, ai, course.id, user.id)
    return course_out(session, course, user)


@router.post("/courses", response_model=CourseOut, status_code=201)
def create_course(
    body: CourseCreate,
    user: UserDep,
    session: SessionDep,
    ai: RequiredAIDep,
    settings: SettingsDep,
    factory: FactoryDep,
    background: BackgroundTasks,
) -> CourseOut:
    """Crée le cours et lance la génération du plan en arrière-plan (suivi : GET du cours)."""
    options = (
        check_course_options(body.ai_options, session, settings, user) if body.ai_options else {}
    )
    try:
        ai = course_ai(ai, options, session, settings, user, factory)
    except AIError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    level, end = service.level_bounds(body.format, body.level, body.level_end)
    try:
        course = service.new_course(
            session,
            ai.main.name,
            user.id,
            body.topic.strip(),
            level,
            end,
            body.document_ids,
            body.generate_all,
            body.use_papers,
            body.brief,
            options,
            body.format,
            body.level_auto,
        )
    except LookupError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    # L'idée gardée sur ce sujet est devenue un cours.
    saved_ideas.forget_topic(session, user.id, course.topic)
    session.commit()
    jobs.jobs.courses.add(course.id)
    background.add_task(jobs.run_plan, factory, ai, course.id, user.id)
    return course_out(session, course, user)


@router.post("/courses/{course_id}/generate", response_model=CourseOut, status_code=202)
def generate_course(
    course: WritableCourseDep,
    user: UserDep,
    session: SessionDep,
    ai: AIDep,
    settings: SettingsDep,
    factory: FactoryDep,
    background: BackgroundTasks,
) -> CourseOut:
    """Génère tout ce qui manque ; reprend après une erreur. Plan raté : relance le plan."""
    not_by_claude(course)
    ai = _ai_of(ai, course, session, settings, user, factory)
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


@router.post(
    "/courses/{course_id}/levels/{level_id}/generate", response_model=CourseOut, status_code=202
)
def generate_level(
    level_id: int,
    course: WritableCourseDep,
    user: UserDep,
    session: SessionDep,
    ai: AIDep,
    settings: SettingsDep,
    factory: FactoryDep,
    background: BackgroundTasks,
) -> CourseOut:
    """Génère tout ce qui manque d'un niveau (et relance son plan s'il a échoué)."""
    not_by_claude(course)
    ai = _ai_of(ai, course, session, settings, user, factory)
    level = next((lv for lv in course.levels if lv.id == level_id), None)
    if level is None:
        raise HTTPException(status_code=404, detail="Niveau introuvable")
    if course.visibility == "public" and level.status == service.TODO:
        # Contenu public vérifié avant publication : un nouveau chapitre le contournerait.
        raise HTTPException(
            status_code=409,
            detail="Ce cours est dans le catalogue public : retire-le du catalogue pour "
            "préparer ce chapitre.",
        )
    if course.id in jobs.jobs.courses:
        raise HTTPException(status_code=409, detail="Une génération est déjà en cours.")
    if course.status != "ready":
        raise HTTPException(status_code=409, detail="Le cours n'est pas encore découpé en niveaux.")
    course.error = None
    session.commit()
    jobs.jobs.courses.add(course.id)
    jobs.jobs.levels.add(level.id)
    background.add_task(jobs.run_level, factory, ai, course.id, level.id, user.id)
    return course_out(session, course, user)


@router.post("/courses/{course_id}/stop", response_model=CourseOut)
async def stop_generation(
    course: WritableCourseDep, user: UserDep, session: SessionDep
) -> CourseOut:
    """Arrête tout ce que l'IA écrit ou relit sur le cours. Ce qui est écrit reste ; l'étape en
    cours est abandonnée (`stopped` le dit). Reprise : les mêmes boutons que pour lancer."""
    # async : l'arrêt se fait dans la boucle où tournent les générations.
    course_id = course.id
    session.rollback()  # rend la connexion : l'attente peut durer plusieurs secondes
    try:
        await jobs.stop(course_id)
    except TimeoutError as exc:
        raise HTTPException(
            status_code=503,
            detail="L'arrêt prend plus de temps que prévu : il va se terminer seul.",
        ) from exc
    session.expire_all()  # écrit entre-temps par les tâches arrêtées
    return course_out(session, course, user)


@router.put("/courses/{course_id}/unlock", response_model=CourseOut)
def set_unlock(
    course_id: int, body: CourseUnlockIn, user: UserDep, session: SessionDep
) -> CourseOut:
    """Cours en chapitres : lève (ou remet) l'ordre imposé, pour ce compte seulement (auteur ou
    lecteur) ; utile quand on connaît déjà certaines parties."""
    course = get_course_or_404(session, user, course_id)
    if not service.is_chapters(course):
        raise HTTPException(
            status_code=409, detail="Seul un cours en chapitres peut lever l'ordre imposé."
        )
    service.set_unlocked(session, user.id, course, body.unlocked)
    return course_out(session, course, user)


@router.get("/courses/{course_id}", response_model=CourseOut)
def get_course(course_id: int, user: UserDep, session: SessionDep) -> CourseOut:
    return course_out(session, get_course_or_404(session, user, course_id), user)


def _sources_out(course: Course) -> CourseSourcesOut:
    ranked = sources.rank(course, sources.collect(course))
    ranking = course.sources_ranking or {}
    return CourseSourcesOut(
        sources=[
            CourseSourceOut(
                key=s.key,
                kind=s.kind,
                title=s.title,
                url=s.url,
                paper=paper_out(s.paper) if s.paper is not None else None,
                tier=s.tier,
                note=s.note,
                base=s.base,
                cited_in=[SourceLesson(id=u.id, title=u.title) for u in s.cited_in],
                suggested_in=[SourceLesson(id=u.id, title=u.title) for u in s.suggested_in],
                reasons=s.reasons,
            )
            for s in ranked
        ],
        ranked_by=ranking.get("by") if ranking.get("items") else None,
        ranked_at=ranking.get("at") if ranking.get("items") else None,
    )


@router.get("/courses/{course_id}/sources", response_model=CourseSourcesOut)
def get_sources(course_id: int, user: UserDep, session: SessionDep) -> CourseSourcesOut:
    """Papiers et documents du cours, les plus importants et les plus intéressants d'abord."""
    course = get_course_or_404(session, user, course_id)
    sources.preload(session, course)
    return _sources_out(course)


@router.post("/courses/{course_id}/sources/rank", response_model=CourseSourcesOut)
async def rank_sources(
    course: WritableCourseDep,
    user: UserDep,
    session: SessionDep,
    ai: AIDep,
    settings: SettingsDep,
    factory: FactoryDep,
) -> CourseSourcesOut:
    """L'IA choisit les sources essentielles et les pépites (IA économique s'il y en a une)."""
    ai = _ai_of(ai, course, session, settings, user, factory)
    sources.preload(session, course)
    if not sources.collect(course):
        raise HTTPException(status_code=409, detail="Ce cours n'a pas encore de source.")
    provider = ai.light or ai.main
    try:
        course.sources_ranking = await sources.rank_with_ai(provider, course)
    except AIError as exc:
        raise ai_failure(exc, provider, user, "classement des sources") from exc
    session.commit()
    return _sources_out(course)


@router.delete("/courses/{course_id}", status_code=204)
def delete_course(course_id: int, user: UserDep, session: SessionDep) -> Response:
    session.delete(owned_course_or_404(session, user, course_id))
    pool.close(session, coauthors.context(course_id))
    session.commit()
    return Response(status_code=204)


@router.get("/lessons/{lesson_id}", response_model=LessonOut)
def get_lesson(lesson_id: int, user: UserDep, session: SessionDep) -> LessonOut:
    return _lesson_out(session, _get_lesson_or_404(session, user, lesson_id), user)


@router.post("/lessons/{lesson_id}/seen", status_code=204)
def mark_lesson_seen(lesson_id: int, user: UserDep, session: SessionDep) -> None:
    """Le front l'appelle quand un résumé express s'affiche avec son contenu : l'examen du
    niveau s'ouvre (on a vu l'essentiel). Pas dans le GET : un préchargement ne compte pas."""
    lesson = _get_lesson_or_404(session, user, lesson_id)
    if lesson.kind != "recap":
        raise HTTPException(status_code=422, detail="Seul un résumé express se marque comme vu")
    progress = service.progress_of(session, user.id, lesson.module.course)
    if lesson.blocks is None or service.is_locked(lesson, progress):
        raise HTTPException(status_code=409, detail="Ce résumé express n'est pas encore lisible")
    service.mark_seen(session, user.id, lesson)


def _writable_lesson(lesson_id: int, user: UserDep, session: SessionDep) -> Lesson:
    """Leçon que le compte peut faire écrire (vérifié avant de chercher son IA)."""
    lesson = _get_lesson_or_404(session, user, lesson_id)
    course = lesson.module.course
    if not service.can_write(service.role(session, course, user.id)):
        raise HTTPException(
            status_code=403, detail="Seul un auteur du cours peut faire écrire ses leçons."
        )
    # L'auteur peut faire écrire ses leçons à l'avance (comme « Tout générer ») ; seul
    # l'examen attend qu'il soit ouvert, comme avant.
    if lesson.kind == "exam":
        reason = service.lock_reason(lesson, service.progress_of(session, user.id, course))
        if reason is not None:
            raise HTTPException(status_code=409, detail=reason)
    return lesson


@router.post("/lessons/{lesson_id}/generate", response_model=LessonOut)
def generate_lesson(
    lesson: Annotated[Lesson, Depends(_writable_lesson)],
    user: UserDep,
    session: SessionDep,
    ai: AIDep,
    settings: SettingsDep,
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
    if service.is_chapters(lesson.module.course):
        raise HTTPException(
            status_code=409,
            detail="Un cours se révise avec l'assistant : ses points ne s'écrivent pas à l'avance.",
        )
    ai = _ai_of(ai, lesson.module.course, session, settings, user, factory)
    if apply_review:
        if lesson.review is None:
            raise HTTPException(status_code=409, detail="Cette leçon n'a pas encore été relue.")
        force = True
    if lesson.blocks is not None and not force:
        return _lesson_out(session, lesson, user)
    not_by_claude(lesson.module.course)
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
        background.add_task(
            jobs.run_lesson,
            factory,
            ai,
            lesson.module.course_id,
            lesson.id,
            user.id,
            force,
            apply_review,
        )
    return _lesson_out(session, lesson, user)


@router.post("/lessons/{lesson_id}/review", response_model=LessonOut, status_code=202)
def review_lesson(
    lesson: Annotated[Lesson, Depends(_writable_lesson)],
    user: UserDep,
    session: SessionDep,
    ai: AIDep,
    settings: SettingsDep,
    factory: FactoryDep,
    background: BackgroundTasks,
) -> LessonOut:
    """Fait relire la leçon par l'IA de revue, en arrière-plan ; suivi : GET de la leçon."""
    # La relecture peut mener à une réécriture : c'est à l'app de la faire.
    not_by_claude(lesson.module.course)
    ai = _ai_of(ai, lesson.module.course, session, settings, user, factory)
    if lesson.blocks is None:
        raise HTTPException(status_code=409, detail="La leçon n'a pas encore été générée")
    ai = coauthors.writer_ai(session, ai, lesson)
    if ai.review is None:
        raise HTTPException(
            status_code=422, detail="Choisis d'abord une IA de revue dans Réglages."
        )
    if jobs.jobs.lesson_running(lesson.id):
        raise HTTPException(status_code=409, detail="La leçon est en cours d'écriture.")
    if not jobs.jobs.review_running(lesson.id):
        lesson.review_error = None
        session.commit()
        jobs.jobs.start_review(lesson.id)
        background.add_task(
            jobs.run_review, factory, ai, lesson.module.course_id, lesson.id, user.id
        )
    return _lesson_out(session, lesson, user)


@router.post("/lessons/{lesson_id}/papers", response_model=LessonOut)
async def suggest_papers(
    lesson: Annotated[Lesson, Depends(_writable_lesson)],
    user: UserDep,
    session: SessionDep,
    provider: ProviderDep,
    ai: AIDep,
    settings: SettingsDep,
    factory: FactoryDep,
    background: BackgroundTasks,
) -> LessonOut:
    """« Pour aller plus loin » : cherche de vrais papiers et en choisit quelques-uns."""
    if lesson.blocks is None:
        raise HTTPException(status_code=409, detail="La leçon n'a pas encore été générée")
    try:
        await papers.suggest_for_lesson(session, provider, lesson)
    except PaperSearchError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except AIError as exc:
        raise ai_failure(exc, provider, user, "choix de papiers") from exc
    # Nouvelles lectures : sources du cours reclassées en arrière-plan, par l'IA économique
    # (sinon principale) comme les autres classements (facultatif, un échec est ignoré).
    course = lesson.module.course
    ai = _ai_of(ai, course, session, settings, user, factory)
    background.add_task(jobs.run_source_rank, factory, ai.light or ai.main, course.id)
    return _lesson_out(session, lesson, user)


class OpenAnswerIn(BaseModel):
    block: OpenAnswerBlock
    answer: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=grading.MAX_ANSWER_CHARS),
    ]


def _blocks_of(session: Session, user: User, lesson: Lesson) -> list[Any]:
    """Blocs que ce compte peut voir pour cette leçon : la leçon, sa version adaptée, les
    copies gardées dans son carnet d'erreurs (la leçon a pu être réécrite depuis)."""
    found: list[Any] = list(lesson.blocks or [])
    adapted = profile.adaptation_of(session, user.id, lesson.id)
    if adapted is not None and adapted.blocks is not None:
        found.extend(adapted.blocks)
    found.extend(
        session.scalars(
            select(Mistake.block).where(Mistake.user_id == user.id, Mistake.lesson_id == lesson.id)
        )
    )
    return found


@router.post("/lessons/{lesson_id}/open-answer", response_model=grading.GradeOut)
async def grade_open_answer(
    lesson_id: int, body: OpenAnswerIn, user: UserDep, session: SessionDep, provider: ProviderDep
) -> grading.GradeOut:
    """Correction par l'IA (principale) du compte d'une question à réponse ouverte."""
    lesson = _get_lesson_or_404(session, user, lesson_id)
    if not any(grading.same_block(b, body.block) for b in _blocks_of(session, user, lesson)):
        raise HTTPException(status_code=404, detail="Question introuvable dans cette leçon")
    try:
        with meter.context(purpose="grading", **meter.of(lesson.module.course)):
            return await grading.grade(provider, body.block, body.answer.strip())
    except AIError as exc:
        raise ai_failure(exc, provider, user, "correction d'une réponse ouverte") from exc


@router.post("/lessons/{lesson_id}/progress", response_model=LessonOut)
def record_progress(
    lesson_id: int, body: ProgressIn, user: UserDep, session: SessionDep
) -> LessonOut:
    if body.correct > body.total:
        raise HTTPException(status_code=422, detail="correct ne peut pas dépasser total")
    lesson = _get_lesson_or_404(session, user, lesson_id)
    progress = service.progress_of(session, user.id, lesson.module.course)
    reason = service.lock_reason(lesson, progress)
    if reason is not None:
        raise HTTPException(status_code=409, detail=reason)
    if lesson.blocks is None:
        raise HTTPException(status_code=409, detail="La leçon n'a pas encore été générée")
    # Le compte a pu faire la version adaptée pour lui : ses exercices comptent aussi.
    adapted = profile.adaptation_of(session, user.id, lesson.id)
    totals = {exercise_count(lesson.blocks)}
    if adapted is not None and adapted.blocks is not None:
        totals.add(exercise_count(adapted.blocks))
    if body.total not in totals:
        raise HTTPException(
            status_code=422, detail="total doit être le nombre d'exercices de la leçon"
        )
    blocks = lesson.blocks
    if body.adapted:
        if adapted is None or adapted.blocks is None:
            raise HTTPException(status_code=422, detail="Pas de version adaptée pour ce compte")
        blocks = adapted.blocks
    if body.answers and not learning.answers_match(blocks, body.answers, body.correct, body.total):
        raise HTTPException(
            status_code=422,
            detail="Les réponses doivent couvrir chaque exercice une fois et donner le score",
        )
    before = learning.before_step(lesson, progress)
    service.record_progress(session, user.id, lesson, body.correct, body.total)
    reward = learning.after_step(
        session,
        user.id,
        lesson,
        before,
        body.correct,
        body.total,
        body.answers,
        blocks,
        body.adapted,
    )
    out = _lesson_out(session, lesson, user)
    out.reward = reward
    return out
