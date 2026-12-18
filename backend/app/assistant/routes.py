"""Routes de l'assistant global."""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.ai.base import AIError, Provider
from app.ai.routes import ai_failure, get_provider
from app.assistant import service
from app.auth.routes import UserDep
from app.db import get_session
from app.models import AssistantMessage
from app.profile.routes import NoteOut, note_out

router = APIRouter(prefix="/api")

SessionDep = Annotated[Session, Depends(get_session)]


class AssistantIn(BaseModel):
    content: str = Field(min_length=1, max_length=4000)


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


@router.get("/assistant", response_model=list[AssistantMessageOut])
def get_history(user: UserDep, session: SessionDep) -> list[AssistantMessageOut]:
    return [_out(m) for m in service.history(session, user.id)]


@router.post("/assistant", response_model=AssistantReply)
async def ask(
    body: AssistantIn,
    user: UserDep,
    session: SessionDep,
    provider: Annotated[Provider, Depends(get_provider)],
) -> AssistantReply:
    try:
        reply, remembered = await service.ask(session, provider, user.id, body.content.strip())
    except AIError as exc:
        raise ai_failure(exc, provider, user, "assistant") from exc
    return AssistantReply(message=_out(reply), remembered=[note_out(n) for n in remembered])


@router.delete("/assistant", status_code=204)
def clear_history(user: UserDep, session: SessionDep) -> Response:
    """Efface la conversation (la mémoire du profil reste, elle se gère dans le profil)."""
    service.clear(session, user.id)
    return Response(status_code=204)
