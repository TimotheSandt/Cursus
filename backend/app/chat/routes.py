"""Route du tuteur."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.ai.base import AIError, Provider
from app.chat.service import ChatMessage, answer
from app.courses.routes import get_provider
from app.courses.service import get_course
from app.db import get_session
from app.models import Lesson

router = APIRouter(prefix="/api")


class ChatIn(BaseModel):
    messages: list[ChatMessage] = Field(min_length=1, max_length=40)
    course_id: int | None = None
    lesson_id: int | None = None


class ChatSource(BaseModel):
    ref: int
    document_id: int
    filename: str
    page: int | None
    excerpt: str


class ChatOut(BaseModel):
    answer: str
    sources: list[ChatSource]


@router.post("/chat", response_model=ChatOut)
async def chat(
    body: ChatIn,
    session: Annotated[Session, Depends(get_session)],
    provider: Annotated[Provider, Depends(get_provider)],
) -> ChatOut:
    if body.messages[-1].role != "user":
        raise HTTPException(status_code=422, detail="Le dernier message doit venir de l'élève")
    lesson = session.get(Lesson, body.lesson_id) if body.lesson_id else None
    if body.lesson_id and lesson is None:
        raise HTTPException(status_code=404, detail="Leçon introuvable")
    course_id = lesson.module.course_id if lesson else body.course_id
    course = get_course(session, course_id) if course_id else None
    if course_id and course is None:
        raise HTTPException(status_code=404, detail="Cours introuvable")
    try:
        text, sources = await answer(session, provider, body.messages, course, lesson)
    except AIError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return ChatOut(answer=text, sources=[ChatSource(**s) for s in sources])
