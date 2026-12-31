"""Routes de l'assistant global."""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.ai.base import AIError, Provider
from app.ai.options import RoleIn
from app.ai.routes import (
    FactoryDep,
    SettingsDep,
    ai_failure,
    check_use_choice,
    require_provider,
    use_provider,
)
from app.assistant import service
from app.auth.routes import UserDep
from app.courses.service import get_course
from app.db import get_session
from app.models import AssistantMessage
from app.profile.routes import NoteOut, note_out

router = APIRouter(prefix="/api")

SessionDep = Annotated[Session, Depends(get_session)]


class AssistantIn(BaseModel):
    content: str = Field(min_length=1, max_length=4000)
    # IA choisie dans la discussion (une des IA de secours du compte) ; None : celle des
    # réglages pour l'assistant, sinon l'IA principale.
    ai: RoleIn | None = None


class AssistantMessageOut(BaseModel):
    id: int
    role: str
    content: str
    created_at: datetime


class AssistantReply(BaseModel):
    message: AssistantMessageOut
    remembered: list[NoteOut]


def _out(m: AssistantMessage) -> AssistantMessageOut:
    return AssistantMessageOut(id=m.id, role=m.role, content=m.content, created_at=m.created_at)


def _course_id(session: Session, user_id: int, course_id: int | None) -> int | None:
    """Vérifie que le cours est accessible au compte (404 sinon)."""
    if course_id is not None and get_course(session, user_id, course_id) is None:
        raise HTTPException(status_code=404, detail="Cours introuvable")
    return course_id


@router.get("/assistant", response_model=list[AssistantMessageOut])
def get_history(
    user: UserDep, session: SessionDep, course_id: int | None = None
) -> list[AssistantMessageOut]:
    """Discussion globale, ou celle d'un cours avec `course_id`."""
    course = _course_id(session, user.id, course_id)
    return [_out(m) for m in service.history(session, user.id, course_id=course)]


@router.post("/assistant", response_model=AssistantReply)
async def ask(
    body: AssistantIn,
    user: UserDep,
    session: SessionDep,
    settings: SettingsDep,
    factory: FactoryDep,
    main: Annotated[Provider, Depends(require_provider)],
) -> AssistantReply:
    choice = check_use_choice(body.ai, session, settings, user) if body.ai is not None else None
    provider = use_provider(main, ("assistant",), choice, session, settings, user, factory)
    try:
        reply, remembered = await service.ask(session, provider, user.id, body.content.strip())
    except AIError as exc:
        raise ai_failure(exc, provider, user, "assistant") from exc
    return AssistantReply(message=_out(reply), remembered=[note_out(n) for n in remembered])


@router.delete("/assistant", status_code=204)
def clear_history(user: UserDep, session: SessionDep, course_id: int | None = None) -> Response:
    """Efface la conversation (la mémoire du profil reste, elle se gère dans le profil)."""
    service.clear(session, user.id, _course_id(session, user.id, course_id))
    return Response(status_code=204)
