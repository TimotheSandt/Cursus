"""Routes de la révision menée par l'assistant (ASR-*)."""

from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.ai.base import AIError, Provider
from app.ai.routes import ai_failure, get_provider
from app.auth.routes import UserDep
from app.coach import service
from app.coach.service import CoachError, Pace, Result
from app.courses.service import get_course
from app.db import get_session
from app.models import CoachSession, CoachTurn, CourseLevel
from app.profile.routes import NoteOut, note_out

router = APIRouter(prefix="/api")

SessionDep = Annotated[Session, Depends(get_session)]
ProviderDep = Annotated[Provider, Depends(get_provider)]


class CoachStartIn(BaseModel):
    level_id: int | None = None
    pace: Pace = "normal"
    goal: str = Field(default="", max_length=1000)


class CoachTurnIn(BaseModel):
    message: str = Field(default="", max_length=4000)
    results: list[Result] = Field(default=[], max_length=10)
    # Rythme changé en cours de séance (None : inchangé).
    pace: Pace | None = None
    # L'élève veut s'arrêter : l'assistant fait le bilan.
    finish: bool = False


class CoachTurnOut(BaseModel):
    id: int
    role: str
    content: str
    blocks: list[dict[str, Any]]
    lesson_ids: list[int]
    suggestions: list[str]
    results: list[dict[str, Any]]
    created_at: datetime


class CoachSummaryOut(BaseModel):
    id: int
    course_id: int
    level_id: int | None
    scope: str
    pace: str
    goal: str
    status: str
    covered: int
    total: int
    correct: int
    answered: int
    created_at: datetime
    updated_at: datetime


class CoachOut(CoachSummaryOut):
    covered_ids: list[int]
    turns: list[CoachTurnOut]


class CoachReply(BaseModel):
    session: CoachOut
    remembered: list[NoteOut]


def _turn(t: CoachTurn) -> CoachTurnOut:
    return CoachTurnOut(
        id=t.id,
        role=t.role,
        content=t.content,
        blocks=t.blocks,
        lesson_ids=t.lesson_ids,
        suggestions=t.suggestions,
        results=t.results,
        created_at=t.created_at,
    )


def _summary(session: Session, c: CoachSession) -> dict[str, Any]:
    course = get_course(session, c.user_id, c.course_id)
    assert course is not None
    level = session.get(CourseLevel, c.level_id) if c.level_id else None
    total = len(service.scope_lessons(course, level))
    return {
        "id": c.id,
        "course_id": c.course_id,
        "level_id": c.level_id,
        "scope": level.title if level else "Tout le cours",
        "pace": c.pace,
        "goal": c.goal,
        "status": c.status,
        "covered": len(c.covered),
        "total": total,
        "correct": c.correct,
        "answered": c.answered,
        "created_at": c.created_at,
        "updated_at": c.updated_at,
    }


def _out(session: Session, c: CoachSession) -> CoachOut:
    return CoachOut(
        **_summary(session, c), covered_ids=c.covered, turns=[_turn(t) for t in c.turns]
    )


def _owned(session: Session, user_id: int, coach_id: int) -> CoachSession:
    found = service.get_session_of(session, user_id, coach_id)
    if found is None:
        raise HTTPException(status_code=404, detail="Séance introuvable")
    return found


@router.get("/courses/{course_id}/coach", response_model=list[CoachSummaryOut])
def list_sessions(course_id: int, user: UserDep, session: SessionDep) -> list[CoachSummaryOut]:
    if get_course(session, user.id, course_id) is None:
        raise HTTPException(status_code=404, detail="Cours introuvable")
    return [
        CoachSummaryOut(**_summary(session, c))
        for c in service.list_sessions(session, user.id, course_id)
    ]


@router.post("/courses/{course_id}/coach", response_model=CoachReply, status_code=201)
async def start(
    course_id: int, body: CoachStartIn, user: UserDep, session: SessionDep, provider: ProviderDep
) -> CoachReply:
    course = get_course(session, user.id, course_id)
    if course is None:
        raise HTTPException(status_code=404, detail="Cours introuvable")
    level = None
    if body.level_id is not None:
        level = session.get(CourseLevel, body.level_id)
        if level is None or level.course_id != course.id:
            raise HTTPException(status_code=404, detail="Niveau introuvable")
    try:
        coach = service.new_session(session, user.id, course, level, body.pace, body.goal)
        _, remembered = await service.step(session, provider, coach)
    except CoachError as exc:
        session.rollback()
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except AIError as exc:
        session.rollback()
        raise ai_failure(exc, provider, user, "révision avec l'assistant") from exc
    return CoachReply(session=_out(session, coach), remembered=[note_out(n) for n in remembered])


@router.get("/coach/{coach_id}", response_model=CoachOut)
def get_one(coach_id: int, user: UserDep, session: SessionDep) -> CoachOut:
    return _out(session, _owned(session, user.id, coach_id))


@router.post("/coach/{coach_id}/turns", response_model=CoachReply)
async def play(
    coach_id: int, body: CoachTurnIn, user: UserDep, session: SessionDep, provider: ProviderDep
) -> CoachReply:
    coach = _owned(session, user.id, coach_id)
    message = body.message.strip()
    if not (message or body.results or body.finish):
        raise HTTPException(status_code=422, detail="Message ou résultats attendus")
    try:
        results = service.check_results(coach, body.results)
    except CoachError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if body.pace is not None:
        coach.pace = body.pace
    try:
        _, remembered = await service.step(
            session, provider, coach, message, results, finish=body.finish
        )
    except CoachError as exc:
        session.rollback()
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except AIError as exc:
        session.rollback()
        raise ai_failure(exc, provider, user, "révision avec l'assistant") from exc
    return CoachReply(session=_out(session, coach), remembered=[note_out(n) for n in remembered])


@router.delete("/coach/{coach_id}", status_code=204)
def delete(coach_id: int, user: UserDep, session: SessionDep) -> Response:
    session.delete(_owned(session, user.id, coach_id))
    session.commit()
    return Response(status_code=204)
