"""Routes de l'atelier : propositions d'une leçon, accord, refus, réglage du compte."""

from collections.abc import Callable
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.ai.base import Provider, sees_images
from app.ai.routes import require_provider
from app.auth.routes import UserDep
from app.courses import service as courses
from app.db import get_session, get_session_factory
from app.models import User, UserSettings, Workshop
from app.workshop import service

router = APIRouter(prefix="/api")

SessionDep = Annotated[Session, Depends(get_session)]
FactoryDep = Annotated[Callable[[], Session], Depends(get_session_factory)]
ProviderDep = Annotated[Provider, Depends(require_provider)]


class WorkshopOut(BaseModel):
    id: int
    lesson_id: int
    block_index: int
    status: str
    reason: str
    estimate: dict[str, Any]
    steps: list[Any]
    error: str | None
    finished_at: datetime | None


class WorkshopSettingsIO(BaseModel):
    auto: bool


def _out(workshop: Workshop) -> WorkshopOut:
    status, error = service.shown_status(workshop)
    return WorkshopOut(
        id=workshop.id,
        lesson_id=workshop.lesson_id,
        block_index=workshop.block_index,
        status=status,
        reason=workshop.reason,
        estimate=workshop.estimate,
        steps=workshop.steps,
        error=error,
        finished_at=workshop.finished_at,
    )


def _owned(session: Session, user: User, workshop_id: int) -> Workshop:
    """Atelier d'une leçon que ce compte voit et dont il est l'auteur."""
    workshop = session.get(Workshop, workshop_id)
    lesson = None if workshop is None else courses.get_lesson(session, user.id, workshop.lesson_id)
    if workshop is None or lesson is None:
        raise HTTPException(status_code=404, detail="Préparation introuvable")
    if lesson.module.course.user_id != user.id:
        raise HTTPException(status_code=403, detail="Seul l'auteur du cours peut faire ça.")
    return workshop


@router.get("/lessons/{lesson_id}/workshops", response_model=list[WorkshopOut])
def list_workshops(lesson_id: int, user: UserDep, session: SessionDep) -> list[WorkshopOut]:
    """Préparations de la leçon, pour son auteur (les lecteurs n'en voient rien)."""
    lesson = courses.get_lesson(session, user.id, lesson_id)
    if lesson is None:
        raise HTTPException(status_code=404, detail="Leçon introuvable")
    if lesson.module.course.user_id != user.id:
        return []
    return [_out(w) for w in service.of_lesson(session, lesson_id)]


async def _run(factory: Callable[[], Session], provider: Provider, workshop_id: int) -> None:
    with factory() as session:
        workshop = session.get(Workshop, workshop_id)
        if workshop is not None:
            await service.run(session, provider, workshop)


@router.post("/workshops/{workshop_id}/start", response_model=WorkshopOut, status_code=202)
def start_workshop(
    workshop_id: int,
    user: UserDep,
    session: SessionDep,
    provider: ProviderDep,
    factory: FactoryDep,
    background: BackgroundTasks,
) -> WorkshopOut:
    """Accord de l'auteur : la préparation part en arrière-plan."""
    workshop = _owned(session, user, workshop_id)
    if workshop.id in service.running.ids:
        raise HTTPException(status_code=409, detail="Préparation déjà en cours")
    if workshop.status == "done":
        raise HTTPException(status_code=409, detail="Préparation déjà faite")
    if not sees_images(provider):
        raise HTTPException(
            status_code=422,
            detail="Ton IA principale ne lit pas les images : choisis-en une qui les lit "
            "(Claude, Gemini, OpenAI…) dans Réglages.",
        )
    workshop.status, workshop.error = "running", None
    service.running.ids.add(workshop.id)
    session.commit()
    background.add_task(_run, factory, provider, workshop.id)
    return _out(workshop)


@router.post("/workshops/{workshop_id}/decline", response_model=WorkshopOut)
def decline_workshop(workshop_id: int, user: UserDep, session: SessionDep) -> WorkshopOut:
    workshop = _owned(session, user, workshop_id)
    if workshop.id in service.running.ids:
        raise HTTPException(status_code=409, detail="Préparation en cours")
    workshop.status = "declined"
    session.commit()
    return _out(workshop)


@router.get("/settings/workshop", response_model=WorkshopSettingsIO)
def get_workshop_settings(user: UserDep, session: SessionDep) -> WorkshopSettingsIO:
    return WorkshopSettingsIO(auto=service.settings_auto(session, user.id))


@router.put("/settings/workshop", response_model=WorkshopSettingsIO)
def put_workshop_settings(
    body: WorkshopSettingsIO, user: UserDep, session: SessionDep
) -> WorkshopSettingsIO:
    found = session.get(UserSettings, user.id)
    if found is None:
        found = UserSettings(user_id=user.id)
        session.add(found)
    found.workshop_auto = body.auto
    session.commit()
    return body
