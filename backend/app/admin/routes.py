"""Routes de l'espace d'administration (`/api/admin`), réservées à l'administrateur."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from app.admin import service
from app.admin.schemas import (
    AccountIn,
    AccountOut,
    DeleteIn,
    LoginProviderIn,
    LoginProviderOut,
    QuestionIn,
    RemoveIn,
    ReportsOut,
    ResetOut,
    SharedCourseOut,
    SiteIn,
    SiteOut,
)
from app.auth import crypto, external
from app.auth.routes import AdminDep, SettingsDep
from app.auth.service import RESET_LIFETIME, registration_open, weak_passwords_allowed
from app.config import Settings
from app.db import get_session
from app.models import Course, TriviaQuestion, User

router = APIRouter(prefix="/api/admin")

SessionDep = Annotated[Session, Depends(get_session)]


def _target(user_id: int, _: AdminDep, session: SessionDep) -> User:
    """Compte visé. Un administrateur ne se bloque, ne se suspend ni ne se supprime ici."""
    user = session.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="Compte introuvable")
    if user.is_admin:
        raise HTTPException(status_code=409, detail="Impossible sur un compte administrateur.")
    return user


TargetDep = Annotated[User, Depends(_target)]


def _course(course_id: int, _: AdminDep, session: SessionDep) -> Course:
    """Cours visé, seulement s'il est (ou était) partagé : les cours privés restent invisibles."""
    course = session.get(Course, course_id)
    if course is None or not (
        course.visibility == "public" or course.share_token or course.removed_reason
    ):
        raise HTTPException(status_code=404, detail="Cours partagé introuvable")
    return course


SharedCourseDep = Annotated[Course, Depends(_course)]


@router.get("/accounts", response_model=list[AccountOut])
def list_accounts(_: AdminDep, session: SessionDep) -> list[AccountOut]:
    return service.accounts(session)


@router.put("/accounts/{user_id}", response_model=list[AccountOut])
def update_account(body: AccountIn, user: TargetDep, session: SessionDep) -> list[AccountOut]:
    if body.sharing_blocked is not None:
        service.set_sharing_blocked(session, user, body.sharing_blocked)
    if body.quiz_editor is not None:
        service.set_quiz_editor(session, user, body.quiz_editor)
    if body.suspended is not None:
        service.set_suspended(session, user, body.suspended)
    return service.accounts(session)


@router.post("/accounts/{user_id}/password-link", response_model=ResetOut)
def password_link(user: TargetDep, session: SessionDep) -> ResetOut:
    """Lien à usage unique, à envoyer soi-même (l'app n'envoie pas d'e-mail)."""
    token = service.new_password_link(session, user)
    return ResetOut(token=token, hours=int(RESET_LIFETIME.total_seconds() // 3600))


@router.post("/accounts/{user_id}/delete", status_code=204)
def delete_account(
    body: DeleteIn, user: TargetDep, admin: AdminDep, session: SessionDep
) -> Response:
    if body.confirm.strip() != service.label(user):
        raise HTTPException(status_code=422, detail="Le nom recopié n'est pas celui du compte.")
    service.delete_account(session, admin, user, body.keep_public)
    return Response(status_code=204)


@router.get("/courses", response_model=list[SharedCourseOut])
def shared_courses(_: AdminDep, session: SessionDep) -> list[SharedCourseOut]:
    return service.shared_courses(session)


@router.post("/courses/{course_id}/remove", status_code=204)
def remove_course(body: RemoveIn, course: SharedCourseDep, session: SessionDep) -> Response:
    """Sort le cours du catalogue et coupe son lien ; l'auteur voit pourquoi."""
    service.remove_course(session, course, body.reason)
    return Response(status_code=204)


@router.post("/courses/{course_id}/allow", status_code=204)
def allow_course(course: SharedCourseDep, session: SessionDep) -> Response:
    service.allow_course(session, course)
    return Response(status_code=204)


@router.get("/reports", response_model=ReportsOut)
def reports(_: AdminDep, session: SessionDep) -> ReportsOut:
    return service.reports(session)


@router.post("/courses/{course_id}/dismiss", status_code=204)
def dismiss_reports(course: SharedCourseDep, session: SessionDep) -> Response:
    service.dismiss_course(session, course)
    return Response(status_code=204)


@router.post("/questions/{question_id}", status_code=204)
def settle_question(
    question_id: int, body: QuestionIn, _: AdminDep, session: SessionDep
) -> Response:
    question = session.get(TriviaQuestion, question_id)
    if question is None or question.deleted:
        raise HTTPException(status_code=404, detail="Question introuvable")
    service.settle_question(session, question, body.keep)
    return Response(status_code=204)


def _site(session: Session, settings: Settings) -> SiteOut:
    return SiteOut(
        registration_open=registration_open(session, settings),
        allow_weak_passwords=weak_passwords_allowed(session),
        actions=service.actions(session),
    )


@router.get("/site", response_model=SiteOut)
def site(_: AdminDep, session: SessionDep, settings: SettingsDep) -> SiteOut:
    return _site(session, settings)


@router.put("/site", response_model=SiteOut)
def update_site(body: SiteIn, _: AdminDep, session: SessionDep, settings: SettingsDep) -> SiteOut:
    if body.registration_open is not None:
        service.set_registration(session, body.registration_open)
    if body.allow_weak_passwords is not None:
        service.set_weak_passwords(session, body.allow_weak_passwords)
    return _site(session, settings)


@router.get("/login-providers", response_model=list[LoginProviderOut])
def login_providers(
    _: AdminDep, session: SessionDep, settings: SettingsDep
) -> list[LoginProviderOut]:
    return service.login_providers(session, settings)


@router.put("/login-providers/{kind}", response_model=list[LoginProviderOut])
def save_login_provider(
    kind: external.Kind,
    body: LoginProviderIn,
    _: AdminDep,
    session: SessionDep,
    settings: SettingsDep,
) -> list[LoginProviderOut]:
    saved = external.credentials(session, settings, kind)
    secret = body.secret or (saved[1] if saved else None)
    if secret is None:
        raise HTTPException(status_code=422, detail="Il manque le secret.")
    if external.credentials_refused(settings, kind, body.client_id, secret):
        label = external.SERVICES[kind].label
        raise HTTPException(
            status_code=422, detail=f"{label} refuse cet identifiant ou ce secret : vérifie-les."
        )
    try:
        service.save_login_provider(session, settings, kind, body.client_id, secret)
    except crypto.KeyStoreError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return service.login_providers(session, settings)


@router.delete("/login-providers/{kind}", response_model=list[LoginProviderOut])
def remove_login_provider(
    kind: external.Kind, _: AdminDep, session: SessionDep, settings: SettingsDep
) -> list[LoginProviderOut]:
    service.remove_login_provider(session, kind)
    return service.login_providers(session, settings)
