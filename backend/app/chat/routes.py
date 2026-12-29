"""Route du tuteur."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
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
from app.assistant.service import save_course_exchange
from app.auth.routes import UserDep
from app.chat.service import ChatMessage, answer
from app.courses.routes import paper_out
from app.courses.schemas import PaperOut
from app.courses.service import get_course, get_lesson
from app.db import get_session

router = APIRouter(prefix="/api")


class ChatIn(BaseModel):
    messages: list[ChatMessage] = Field(min_length=1, max_length=40)
    course_id: int | None = None
    lesson_id: int | None = None
    # IA choisie dans la discussion (une des IA de secours du compte) ; None : celle des
    # réglages pour l'assistant, sinon l'IA principale.
    ai: RoleIn | None = None


class ChatSource(BaseModel):
    ref: int
    document_id: int
    filename: str
    page: int | None
    excerpt: str
    url: str | None = None  # page web d'origine


class ChatOut(BaseModel):
    answer: str
    sources: list[ChatSource]
    # Vrais papiers trouvés quand le tuteur en propose (vide sinon).
    papers: list[PaperOut] = []


@router.post("/chat", response_model=ChatOut)
async def chat(
    body: ChatIn,
    user: UserDep,
    session: Annotated[Session, Depends(get_session)],
    settings: SettingsDep,
    factory: FactoryDep,
    main: Annotated[Provider, Depends(require_provider)],
) -> ChatOut:
    if body.messages[-1].role != "user":
        raise HTTPException(status_code=422, detail="Le dernier message doit venir de l'élève")
    lesson = get_lesson(session, user.id, body.lesson_id) if body.lesson_id else None
    if body.lesson_id and lesson is None:
        raise HTTPException(status_code=404, detail="Leçon introuvable")
    course_id = lesson.module.course_id if lesson else body.course_id
    course = get_course(session, user.id, course_id) if course_id else None
    if course_id and course is None:
        raise HTTPException(status_code=404, detail="Cours introuvable")
    choice = check_use_choice(body.ai, session, settings, user) if body.ai is not None else None
    provider = use_provider(main, ("assistant",), choice, session, settings, user, factory)
    try:
        text, sources, found = await answer(
            session, provider, body.messages, course, lesson, user.id
        )
    except AIError as exc:
        raise ai_failure(exc, provider, user, "tuteur") from exc
    if course is not None:
        # Discussion propre au cours, gardée d'une visite à l'autre (GET /api/assistant?course_id=).
        save_course_exchange(session, user.id, course.id, body.messages[-1].content, text)
    return ChatOut(
        answer=text,
        sources=[ChatSource(**s) for s in sources],
        papers=[paper_out(p) for p in found],
    )
