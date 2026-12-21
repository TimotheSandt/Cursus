"""Routes de la révision menée par l'assistant (ASR-*)."""

from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.base import AIError, Provider
from app.ai.routes import ai_failure, get_provider
from app.auth.routes import UserDep
from app.coach import extras, service
from app.coach.service import CoachError, Pace, Result
from app.courses import grading
from app.courses.service import get_course
from app.db import get_session
from app.models import CoachSession, CoachTurn, Course, CourseLevel, Lesson
from app.profile.routes import NoteOut, note_out
from app.usage import meter

router = APIRouter(prefix="/api")

SessionDep = Annotated[Session, Depends(get_session)]
ProviderDep = Annotated[Provider, Depends(get_provider)]


class CoachStartIn(BaseModel):
    level_id: int | None = None
    pace: Pace = "normal"
    goal: str = Field(default="", max_length=1000)
    # Faire le point d'abord (échange + petit test) ; faux : plan tout de suite.
    diagnostic: bool = True


class CoachTurnIn(BaseModel):
    message: str = Field(default="", max_length=4000)
    results: list[Result] = Field(default=[], max_length=10)
    # Rythme changé en cours de séance (None : inchangé).
    pace: Pace | None = None
    # L'élève veut s'arrêter : l'assistant fait le bilan.
    finish: bool = False


class OpenAnswerIn(BaseModel):
    index: int = Field(ge=0)
    answer: str = Field(min_length=1, max_length=6000)


class SheetIn(BaseModel):
    # Modification demandée à l'assistant ; vide : écrire (ou réécrire) la fiche.
    request: str = Field(default="", max_length=2000)


class RaceResultIn(BaseModel):
    correct: int = Field(ge=0)
    seconds: float = Field(gt=0, le=3600)


class PlanItemOut(BaseModel):
    lesson_id: int
    title: str
    priority: str
    reason: str
    covered: bool


class RaceOut(BaseModel):
    questions: list[dict[str, Any]]
    best: dict[str, Any] | None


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
    phase: str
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
    plan: list[PlanItemOut]
    sheet: str | None
    race: RaceOut | None
    turns: list[CoachTurnOut]


class RaceResultOut(BaseModel):
    best: bool
    session: CoachOut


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
        "phase": c.phase,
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
    titles = {
        le.id: le.title
        for le in session.scalars(
            select(Lesson).where(Lesson.id.in_([i["lesson_id"] for i in c.plan or []]))
        )
    }
    plan = [
        PlanItemOut(**item, title=titles[item["lesson_id"]], covered=item["lesson_id"] in c.covered)
        for item in c.plan or []
        if item["lesson_id"] in titles
    ]
    race = RaceOut(questions=c.race["questions"], best=c.race.get("best")) if c.race else None
    return CoachOut(
        **_summary(session, c),
        covered_ids=c.covered,
        plan=plan,
        sheet=c.sheet,
        race=race,
        turns=[_turn(t) for t in c.turns],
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
        coach = service.new_session(
            session, user.id, course, level, body.pace, body.goal, body.diagnostic
        )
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


@router.post("/coach/{coach_id}/open-answer", response_model=grading.GradeOut)
async def grade_open_answer(
    coach_id: int, body: OpenAnswerIn, user: UserDep, session: SessionDep, provider: ProviderDep
) -> grading.GradeOut:
    """Correction par l'IA d'une question ouverte posée au dernier tour de la séance."""
    coach = _owned(session, user.id, coach_id)
    try:
        block = service.open_question(coach, body.index)
    except CoachError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    try:
        course = session.get(Course, coach.course_id)
        with meter.context(purpose="grading", **meter.of(course)):
            return await grading.grade(provider, block, body.answer.strip())
    except AIError as exc:
        raise ai_failure(exc, provider, user, "correction d'une réponse ouverte") from exc


@router.post("/coach/{coach_id}/sheet", response_model=CoachOut)
async def write_sheet(
    coach_id: int, body: SheetIn, user: UserDep, session: SessionDep, provider: ProviderDep
) -> CoachOut:
    """Écrit la fiche de révision, ou la modifie selon la demande de l'élève."""
    coach = _owned(session, user.id, coach_id)
    try:
        await extras.write_sheet(session, provider, coach, body.request.strip())
    except AIError as exc:
        session.rollback()
        raise ai_failure(exc, provider, user, "fiche de révision") from exc
    return _out(session, coach)


@router.post("/coach/{coach_id}/race", response_model=CoachOut)
async def new_race(
    coach_id: int, user: UserDep, session: SessionDep, provider: ProviderDep
) -> CoachOut:
    """Prépare une course contre la montre sur la séance."""
    coach = _owned(session, user.id, coach_id)
    try:
        await extras.new_race(session, provider, coach)
    except AIError as exc:
        session.rollback()
        raise ai_failure(exc, provider, user, "course contre la montre") from exc
    return _out(session, coach)


@router.post("/coach/{coach_id}/race/result", response_model=RaceResultOut)
def race_result(
    coach_id: int, body: RaceResultIn, user: UserDep, session: SessionDep
) -> RaceResultOut:
    coach = _owned(session, user.id, coach_id)
    try:
        best = extras.race_result(session, coach, body.correct, body.seconds)
    except CoachError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return RaceResultOut(best=best, session=_out(session, coach))


@router.delete("/coach/{coach_id}", status_code=204)
def delete(coach_id: int, user: UserDep, session: SessionDep) -> Response:
    session.delete(_owned(session, user.id, coach_id))
    session.commit()
    return Response(status_code=204)
