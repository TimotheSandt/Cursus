"""Routes du partage, de la publication et du catalogue public."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

from app.ai.base import AIError, Provider
from app.ai.routes import ai_failure, get_provider
from app.auth.routes import UserDep
from app.courses import sharing
from app.courses.routes import (
    OwnedCourseDep,
    course_out,
    get_course_or_404,
    owned_course_or_404,
    summary,
)
from app.courses.schemas import (
    CourseOut,
    CourseSummary,
    Level,
    ReaderOut,
    ShareAccountIn,
    SharingOut,
    SimilarCourse,
)
from app.db import get_session
from app.models import Course

router = APIRouter(prefix="/api")

SessionDep = Annotated[Session, Depends(get_session)]
ProviderDep = Annotated[Provider, Depends(get_provider)]


def _sharing_out(session: Session, course: Course) -> SharingOut:
    return SharingOut(
        link_token=course.share_token,
        visibility=course.visibility,
        readers=[
            ReaderOut(id=u.id, email=u.email if via == "account" else None, via=via)
            for u, via in sharing.readers(session, course)
        ],
    )


@router.get("/courses/{course_id}/sharing", response_model=SharingOut)
def get_sharing(course_id: int, user: UserDep, session: SessionDep) -> SharingOut:
    return _sharing_out(session, owned_course_or_404(session, user, course_id))


@router.post("/courses/{course_id}/sharing/link", response_model=SharingOut)
def enable_link(course_id: int, user: UserDep, session: SessionDep) -> SharingOut:
    """Crée un lien de partage, ou le remplace (l'ancien ne marche plus)."""
    course = owned_course_or_404(session, user, course_id)
    sharing.enable_link(session, course)
    return _sharing_out(session, course)


@router.delete("/courses/{course_id}/sharing/link", response_model=SharingOut)
def disable_link(course_id: int, user: UserDep, session: SessionDep) -> SharingOut:
    course = owned_course_or_404(session, user, course_id)
    sharing.disable_link(session, course)
    return _sharing_out(session, course)


@router.post("/courses/{course_id}/sharing/accounts", response_model=SharingOut)
def share_with_account(
    course_id: int, body: ShareAccountIn, user: UserDep, session: SessionDep
) -> SharingOut:
    course = owned_course_or_404(session, user, course_id)
    try:
        sharing.add_account(session, course, body.email)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return _sharing_out(session, course)


@router.delete("/courses/{course_id}/sharing/readers/{reader_id}", response_model=SharingOut)
def remove_reader(course_id: int, reader_id: int, user: UserDep, session: SessionDep) -> SharingOut:
    course = owned_course_or_404(session, user, course_id)
    sharing.remove_reader(session, course, reader_id)
    return _sharing_out(session, course)


@router.post("/courses/{course_id}/publish", response_model=CourseOut)
async def publish(
    course: OwnedCourseDep, user: UserDep, session: SessionDep, provider: ProviderDep
) -> CourseOut:
    """Publie dans le catalogue : cours complet, sujet général (vérifié par l'IA)."""
    try:
        await sharing.publish(session, provider, course)
    except sharing.PublishRefused as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except AIError as exc:
        raise ai_failure(exc, provider, user, "vérification avant publication") from exc
    return course_out(session, course, user)


@router.delete("/courses/{course_id}/publish", response_model=CourseOut)
def unpublish(course_id: int, user: UserDep, session: SessionDep) -> CourseOut:
    course = owned_course_or_404(session, user, course_id)
    sharing.unpublish(session, course)
    return course_out(session, course, user)


@router.post("/shared/{token}", response_model=CourseOut)
def open_shared(token: str, user: UserDep, session: SessionDep) -> CourseOut:
    """Ouvre un lien de partage : le cours rejoint « Mes cours » du compte connecté.

    POST et non GET : un aperçu de lien ou un préchargement ne doit inscrire personne.
    """
    course = sharing.course_by_token(session, token)
    if course is None:
        raise HTTPException(status_code=404, detail="Lien de partage invalide ou désactivé.")
    sharing.follow(session, course, user.id, "link")
    return course_out(session, course, user)


@router.post("/courses/{course_id}/follow", response_model=CourseOut)
def follow(course_id: int, user: UserDep, session: SessionDep) -> CourseOut:
    """Ajoute un cours public à « Mes cours »."""
    course = get_course_or_404(session, user, course_id)
    sharing.follow(session, course, user.id, "public")
    return course_out(session, course, user)


@router.delete("/courses/{course_id}/follow", status_code=204)
def unfollow(course_id: int, user: UserDep, session: SessionDep) -> Response:
    """Retire de « Mes cours » un cours suivi (celui d'un autre auteur)."""
    course = get_course_or_404(session, user, course_id)
    sharing.remove_reader(session, course, user.id)
    return Response(status_code=204)


@router.get("/catalog", response_model=list[CourseSummary])
def catalog(
    user: UserDep,
    session: SessionDep,
    q: Annotated[str, Query(max_length=200)] = "",
    level: Level | None = None,
) -> list[CourseSummary]:
    return [summary(session, c, user) for c in sharing.catalog(session, q, level)]


@router.get("/catalog/similar", response_model=list[SimilarCourse])
def similar(
    user: UserDep, session: SessionDep, topic: Annotated[str, Query(min_length=2, max_length=300)]
) -> list[SimilarCourse]:
    """Cours publics proches d'un sujet, à proposer avant d'en créer un nouveau."""
    return [
        SimilarCourse(course=summary(session, c, user), score=round(score, 2))
        for c, score in sharing.similar(session, topic)
    ]
