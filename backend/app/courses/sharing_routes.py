"""Routes du partage, de la publication et du catalogue public."""

from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.ai.base import AIError, Provider
from app.ai.routes import SettingsDep, ai_failure, require_provider
from app.auth.routes import SharerDep, UserDep
from app.courses import coauthors, copies, jobs, service, sharing
from app.courses.routes import (
    AIDep,
    FactoryDep,
    OwnedCourseDep,
    _ai_of,
    course_out,
    get_course_or_404,
    not_by_claude,
    owned_course_or_404,
    summary,
    writable_course_or_404,
)
from app.courses.schemas import (
    CourseDocumentsIn,
    CourseOut,
    CourseSummary,
    Level,
    OfferOut,
    ReaderOut,
    ReportIn,
    ReshareOut,
    ShareAccountIn,
    SharedOut,
    SharingOut,
    SimilarCourse,
)
from app.db import get_session
from app.models import Course, CourseOffer, CourseReport

router = APIRouter(prefix="/api")

SessionDep = Annotated[Session, Depends(get_session)]
ProviderDep = Annotated[Provider, Depends(require_provider)]


def _shareable(course: Course) -> None:
    if course.removed_reason is not None:
        raise HTTPException(
            status_code=409,
            detail=f"L'administrateur a retiré ce cours du partage : {course.removed_reason}",
        )


def _sharing_out(session: Session, course: Course) -> SharingOut:
    if service.is_chapters(course):
        # Partagé par copie : les receveurs, et où en est leur dernier partage.
        received = [
            ReaderOut(
                id=u.id,
                email=u.email if o.via == "account" else None,
                via="account" if o.via == "account" else "link",
                state=o.status,
            )
            for u, o in copies.receivers(session, course)
        ]
        known = {r.id for r in received}
        # Lecteurs d'avant le partage par copie : ils gardent l'accès au cours d'origine.
        older = [
            ReaderOut(id=u.id, email=u.email if via == "account" else None, via=via)
            for u, via in sharing.readers(session, course)
            if u.id not in known
        ]
        return SharingOut(
            link_token=course.share_token,
            visibility=course.visibility,
            readers=received + older,
            by_copy=True,
        )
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
def enable_link(course_id: int, user: SharerDep, session: SessionDep) -> SharingOut:
    """Crée un lien de partage, ou le remplace (l'ancien ne marche plus)."""
    course = owned_course_or_404(session, user, course_id)
    _shareable(course)
    sharing.enable_link(session, course)
    return _sharing_out(session, course)


@router.delete("/courses/{course_id}/sharing/link", response_model=SharingOut)
def disable_link(course_id: int, user: UserDep, session: SessionDep) -> SharingOut:
    course = owned_course_or_404(session, user, course_id)
    sharing.disable_link(session, course)
    return _sharing_out(session, course)


@router.post("/courses/{course_id}/sharing/accounts", response_model=SharingOut)
def share_with_account(
    course_id: int, body: ShareAccountIn, user: SharerDep, session: SessionDep
) -> SharingOut:
    course = owned_course_or_404(session, user, course_id)
    _shareable(course)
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


@router.post("/courses/{course_id}/sharing/reshare", response_model=ReshareOut)
def reshare(course_id: int, user: SharerDep, session: SessionDep) -> ReshareOut:
    """Cours en chapitres : repartage à ceux qui ont déjà accepté (ses documents ont changé) ;
    chacun doit de nouveau accepter."""
    course = owned_course_or_404(session, user, course_id)
    if not service.is_chapters(course):
        raise HTTPException(status_code=409, detail="Seul un cours se repartage.")
    _shareable(course)
    return ReshareOut(receivers=copies.reshare(session, course))


@router.put("/courses/{course_id}/documents", response_model=CourseOut)
def set_documents(
    course_id: int,
    body: CourseDocumentsIn,
    user: UserDep,
    session: SessionDep,
    ai: AIDep,
    settings: SettingsDep,
    factory: FactoryDep,
    background: BackgroundTasks,
) -> CourseOut:
    """Cours en chapitres : choisit ses documents parmi ceux du compte. L'assistant s'en sert
    pour réviser ; un document ajouté est rangé par l'IA, qui peut ajouter un chapitre ou
    retoucher un peu la structure (en arrière-plan)."""
    course = writable_course_or_404(session, user, course_id)
    if not service.is_chapters(course):
        raise HTTPException(
            status_code=409, detail="Seul un cours peut changer de documents après sa création."
        )
    try:
        docs = service.owned_documents(session, user.id, sorted(set(body.document_ids)), course)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    added = sorted({d.id for d in docs} - {d.id for d in course.documents})
    if added and course.id in jobs.jobs.courses:
        raise HTTPException(status_code=409, detail="Une préparation est déjà en cours.")
    if added:
        not_by_claude(course)
        ai = _ai_of(ai, course, session, settings, user, factory)
    course.documents = sorted(docs, key=lambda d: d.id)
    if added:
        course.error = None
    session.commit()
    if added:
        jobs.jobs.courses.add(course.id)
        background.add_task(jobs.run_fit_documents, factory, ai, course.id, added, user.id)
    return course_out(session, course, user)


def _offer_out(item: copies.OfferView) -> OfferOut:
    return OfferOut(
        id=item.offer.id,
        via="account" if item.offer.via == "account" else "link",
        title=item.course.title,
        description=item.course.description,
        author_email=item.author.email if item.author and item.offer.via == "account" else None,
        chapters=len(service.core_levels(item.course)),
        documents=len(item.offer.document_ids),
        copy_id=item.copy.id if item.copy else None,
        added=item.added,
        removed=item.removed,
        new_chapters=item.chapters,
        created_at=item.offer.created_at,
    )


@router.get("/offers", response_model=list[OfferOut])
def list_offers(user: UserDep, session: SessionDep) -> list[OfferOut]:
    """Cours partagés avec le compte, en attente de son accord."""
    return [_offer_out(v) for v in copies.pending(session, user.id)]


def _pending_offer(session: Session, user_id: int, offer_id: int) -> CourseOffer:
    item = copies.get_offer(session, user_id, offer_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Partage introuvable ou déjà répondu.")
    return item


@router.post("/offers/{offer_id}/accept", response_model=CourseOut)
def accept_offer(offer_id: int, user: UserDep, session: SessionDep) -> CourseOut:
    """Accepte : sa propre copie du cours, ou la mise à jour de ses documents."""
    copy = copies.accept(session, _pending_offer(session, user.id, offer_id))
    return course_out(session, copy, user)


@router.post("/offers/{offer_id}/decline", status_code=204)
def decline_offer(offer_id: int, user: UserDep, session: SessionDep) -> Response:
    copies.decline(session, _pending_offer(session, user.id, offer_id))
    return Response(status_code=204)


@router.post("/courses/{course_id}/publish", response_model=CourseOut)
async def publish(
    course: OwnedCourseDep, user: SharerDep, session: SessionDep, provider: ProviderDep
) -> CourseOut:
    """Publie dans le catalogue : cours complet, sujet général (vérifié par l'IA)."""
    _shareable(course)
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


@router.post("/shared/{token}", response_model=SharedOut)
def open_shared(token: str, user: UserDep, session: SessionDep) -> SharedOut:
    """Ouvre un lien de partage : un parcours rejoint « Mes cours » du compte connecté ; un
    cours lui est proposé (il en aura sa copie s'il accepte).

    POST et non GET : un aperçu de lien ou un préchargement ne doit inscrire personne.
    """
    course = sharing.course_by_token(session, token)
    if course is None:
        raise HTTPException(status_code=404, detail="Lien de partage invalide ou désactivé.")
    if service.is_chapters(course) and course.user_id != user.id:
        item = copies.offer(session, course, user.id, "link")
        assert item is not None
        return SharedOut(offer=_offer_out(copies.view(session, item)))
    sharing.follow(session, course, user.id, "link")
    return SharedOut(course=course_out(session, course, user))


@router.post("/courses/{course_id}/follow", response_model=CourseOut)
def follow(course_id: int, user: UserDep, session: SessionDep) -> CourseOut:
    """Ajoute un cours public à « Mes cours »."""
    course = get_course_or_404(session, user, course_id)
    sharing.follow(session, course, user.id, "public")
    return course_out(session, course, user)


@router.delete("/courses/{course_id}/follow", status_code=204)
def unfollow(course_id: int, user: UserDep, session: SessionDep) -> Response:
    """Retire de « Mes cours » un cours suivi (celui d'un autre auteur) ; un co-auteur quitte
    d'abord le cours."""
    course = get_course_or_404(session, user, course_id)
    if service.role(session, course, user.id) == "author":
        coauthors.remove(session, course, user.id)
    sharing.remove_reader(session, course, user.id)
    return Response(status_code=204)


@router.post("/courses/{course_id}/report", status_code=204)
def report(course_id: int, body: ReportIn, user: UserDep, session: SessionDep) -> Response:
    """Signale un cours du catalogue à l'administrateur (un signalement par compte)."""
    course = get_course_or_404(session, user, course_id)
    if course.visibility != "public" or course.user_id == user.id:
        raise HTTPException(
            status_code=409, detail="Seul un cours du catalogue, d'un autre auteur, se signale."
        )
    mine = select(CourseReport).where(
        CourseReport.course_id == course.id, CourseReport.user_id == user.id
    )
    found = session.scalars(mine).first()
    if found is not None:
        found.reason = body.reason
    else:
        session.add(CourseReport(course_id=course.id, user_id=user.id, reason=body.reason))
    try:
        session.commit()
    except IntegrityError:  # double clic : le premier signalement suffit
        session.rollback()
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
