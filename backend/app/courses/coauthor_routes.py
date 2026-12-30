"""Routes des cours à plusieurs auteurs (COA-*) : invitations, prêt de l'IA, leçons d'avance."""

from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, HTTPException, Response
from pydantic import BaseModel, Field

from app.ai.routes import SettingsDep
from app.auth.routes import SharerDep, UserDep
from app.courses import coauthors, jobs, service
from app.courses.routes import (
    AIDep,
    FactoryDep,
    SessionDep,
    WritableCourseDep,
    course_out,
    get_course_or_404,
    not_by_claude,
    owned_course_or_404,
)
from app.courses.schemas import CourseFormat, CourseOut

router = APIRouter(prefix="/api")

Limit = Annotated[float | None, Field(gt=0, le=1000)]


class AuthorOut(BaseModel):
    id: int
    username: str
    is_creator: bool
    # Faux : invitation pas encore acceptée.
    accepted: bool
    # Prête son IA au cours.
    lends: bool
    limit_usd: float | None
    spent_usd: float
    # Limite atteinte : son IA est en pause.
    limit_reached: bool
    lessons: int
    # Son IA peut écrire ce que le compte connecté ouvre (faux aussi pour un abonnement, qui ne
    # sert que son titulaire).
    ready: bool


class AuthorsOut(BaseModel):
    authors: list[AuthorOut]
    me: int
    turns: list[int]
    next_author_id: int | None
    # Leçons que le compte peut faire écrire d'avance (0 : aucune, ou son IA ne peut pas).
    ahead: int


class InviteIn(BaseModel):
    username: str = Field(min_length=1, max_length=100)
    # Limite de l'IA du créateur pour ce cours, prise en compte à la première invitation.
    limit_usd: Limit = None


class LendIn(BaseModel):
    lends: bool
    limit_usd: Limit = None


class AheadIn(BaseModel):
    count: int = Field(default=3, ge=1, le=coauthors.MAX_AHEAD)


class InvitationOut(BaseModel):
    course_id: int
    title: str
    description: str
    format: CourseFormat
    levels: int
    creator: str


def _error(exc: coauthors.AuthorError) -> HTTPException:
    return HTTPException(status_code=exc.status, detail=str(exc))


def _authors_out(view: coauthors.AuthorsView, me: int) -> AuthorsOut:
    out = []
    for a in view.authors:
        c = a.contributor
        out.append(
            AuthorOut(
                id=a.user.id,
                username=a.user.username or "Un auteur",
                is_creator=a.is_creator,
                accepted=a.accepted,
                lends=c is not None,
                limit_usd=c.limit_usd if c else None,
                spent_usd=c.spent_usd if c else 0,
                limit_reached=c is not None
                and c.limit_usd is not None
                and c.spent_usd >= c.limit_usd,
                lessons=a.lessons,
                ready=a.ready,
            )
        )
    return AuthorsOut(
        authors=out,
        me=me,
        turns=view.turns[-60:],
        next_author_id=view.next_user_id,
        ahead=view.ahead,
    )


@router.get("/courses/{course_id}/authors", response_model=AuthorsOut)
def read_authors(
    course: WritableCourseDep,
    user: UserDep,
    session: SessionDep,
    settings: SettingsDep,
    factory: FactoryDep,
) -> AuthorsOut:
    return _authors_out(coauthors.view(session, settings, factory, course, user), user.id)


@router.post("/courses/{course_id}/authors", response_model=AuthorsOut, status_code=201)
def invite_author(
    course_id: int,
    body: InviteIn,
    user: SharerDep,
    session: SessionDep,
    settings: SettingsDep,
    factory: FactoryDep,
) -> AuthorsOut:
    """Invite un co-auteur par son pseudo (créateur du cours seulement)."""
    course = owned_course_or_404(session, user, course_id)
    try:
        coauthors.invite(session, settings, factory, course, user, body.username, body.limit_usd)
    except coauthors.AuthorError as exc:
        raise _error(exc) from exc
    return _authors_out(coauthors.view(session, settings, factory, course, user), user.id)


@router.put("/courses/{course_id}/authors/me", response_model=AuthorsOut)
def change_lending(
    course: WritableCourseDep,
    body: LendIn,
    user: UserDep,
    session: SessionDep,
    settings: SettingsDep,
    factory: FactoryDep,
) -> AuthorsOut:
    """Prête son IA au cours (ou change sa limite), ou arrête : effet dès l'appel suivant."""
    try:
        if body.lends:
            coauthors.lend(session, settings, factory, course.id, user.id, body.limit_usd)
        else:
            coauthors.stop_lending(session, course.id, user.id)
    except coauthors.AuthorError as exc:
        raise _error(exc) from exc
    return _authors_out(coauthors.view(session, settings, factory, course, user), user.id)


@router.delete("/courses/{course_id}/authors/{author_id}", status_code=204)
def remove_author(course_id: int, author_id: int, user: UserDep, session: SessionDep) -> Response:
    """Retire un co-auteur ou une invitation (créateur), ou quitte le cours (soi-même)."""
    course = get_course_or_404(session, user, course_id)
    if author_id != user.id:
        course = owned_course_or_404(session, user, course_id)
    try:
        coauthors.remove(session, course, author_id)
    except coauthors.AuthorError as exc:
        raise _error(exc) from exc
    return Response(status_code=204)


@router.post("/courses/{course_id}/authors/ahead", response_model=CourseOut, status_code=202)
def write_ahead(
    course: WritableCourseDep,
    body: AheadIn,
    user: UserDep,
    session: SessionDep,
    ai: AIDep,
    settings: SettingsDep,
    factory: FactoryDep,
    background: BackgroundTasks,
) -> CourseOut:
    """« Écrire mes prochaines leçons » : l'IA du compte prend de l'avance, en arrière-plan. Ces
    leçons comptent comme ses tours, et les autres auteurs les trouvent déjà prêtes."""
    not_by_claude(course)
    if course.visibility == "public":
        raise HTTPException(
            status_code=409, detail="Ce cours est dans le catalogue public : retire-le d'abord."
        )
    turns = coauthors.Turns(settings, factory, course.id, user.id, only_mine=True)
    if turns.ai_of(session, user.id) is None:
        raise HTTPException(
            status_code=409,
            detail="Ton IA ne peut pas écrire ici : prête-la à ce cours, ou relève ta limite.",
        )
    progress = service.progress_of(session, user.id, course)
    ids = [
        le.id
        for le in coauthors.next_lessons(course, progress, body.count)
        if not jobs.jobs.lesson_running(le.id)
    ]
    if not ids:
        raise HTTPException(status_code=409, detail="Il n'y a pas de leçon à écrire d'avance.")
    for lesson_id in ids:
        jobs.jobs.start_lesson(lesson_id)
    background.add_task(
        jobs.run_ahead, factory, coauthors.with_turns(ai, turns), course.id, ids, user.id
    )
    return course_out(session, course, user)


@router.get("/author-invitations", response_model=list[InvitationOut])
def list_invitations(user: UserDep, session: SessionDep) -> list[InvitationOut]:
    """Cours que l'on propose au compte d'écrire à plusieurs."""
    return [
        InvitationOut(
            course_id=course.id,
            title=course.title,
            description=course.description,
            format="cours" if service.is_chapters(course) else "parcours",
            levels=len(service.core_levels(course)),
            creator=creator.username or "Un auteur",
        )
        for course, creator in coauthors.invitations(session, user.id)
    ]


@router.post("/author-invitations/{course_id}/accept", response_model=CourseOut)
def accept_invitation(
    course_id: int,
    body: LendIn,
    user: UserDep,
    session: SessionDep,
    settings: SettingsDep,
    factory: FactoryDep,
) -> CourseOut:
    try:
        course = coauthors.accept(
            session, settings, factory, course_id, user.id, body.lends, body.limit_usd
        )
    except coauthors.AuthorError as exc:
        raise _error(exc) from exc
    return course_out(session, course, user)


@router.post("/author-invitations/{course_id}/decline", status_code=204)
def decline_invitation(course_id: int, user: UserDep, session: SessionDep) -> Response:
    try:
        coauthors.decline(session, course_id, user.id)
    except coauthors.AuthorError as exc:
        raise _error(exc) from exc
    return Response(status_code=204)
