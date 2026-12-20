"""Routes de la culture générale (`/api/culture`)."""

from dataclasses import dataclass
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.ai.base import AIError, Provider
from app.ai.routes import AccountAIDep, ai_failure
from app.auth.routes import UserDep
from app.culture import service
from app.culture.generate import Refused
from app.culture.schemas import (
    AnswerIn,
    AnswerOut,
    CultureOverview,
    QuizIn,
    QuizOut,
    RatingIn,
    RatingOut,
    ReportIn,
    ReportOut,
)
from app.db import get_session
from app.models import TriviaQuiz

router = APIRouter(prefix="/api/culture")

SessionDep = Annotated[Session, Depends(get_session)]


@dataclass(frozen=True)
class CultureAI:
    # IA qui écrit les questions : l'économique, sinon la principale (None : aucune IA).
    writer: Provider | None
    # IA de revue, qui écarte les questions douteuses (facultative).
    reviewer: Provider | None


def culture_ai(ai: AccountAIDep) -> CultureAI:
    if ai is None:
        return CultureAI(None, None)
    return CultureAI(ai.light or ai.main, ai.review)


CultureAIDep = Annotated[CultureAI, Depends(culture_ai)]


def _error(exc: service.CultureError) -> HTTPException:
    return HTTPException(status_code=exc.status, detail=str(exc))


def _quiz(session: Session, user_id: int, quiz_id: int) -> TriviaQuiz:
    quiz = service.get_quiz(session, user_id, quiz_id)
    if quiz is None:
        raise HTTPException(status_code=404, detail="Partie introuvable")
    return quiz


@router.get("", response_model=CultureOverview)
def get_overview(user: UserDep, session: SessionDep, ai: CultureAIDep) -> CultureOverview:
    return service.overview(session, user.id, ai.writer is not None)


@router.post("/quizzes", response_model=QuizOut, status_code=201)
async def create_quiz(
    body: QuizIn, user: UserDep, session: SessionDep, ai: CultureAIDep
) -> QuizOut:
    """Nouvelle partie de 10 questions. L'IA du compte n'écrit des questions que s'il en
    manque de jamais vues dans la banque commune."""
    try:
        quiz = await service.create_quiz(
            session, user, body.kind, body.theme, body.subject, ai.writer, ai.reviewer
        )
    except service.CultureError as exc:
        raise _error(exc) from exc
    except Refused as exc:
        raise HTTPException(status_code=422, detail=f"Sujet refusé : {exc}") from exc
    except AIError as exc:
        if ai.writer is None:  # sans IA, service lève CultureError : ne devrait pas arriver
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        raise ai_failure(exc, ai.writer, user, "questions de culture générale") from exc
    return service.quiz_out(session, user.id, quiz)


@router.get("/quizzes/{quiz_id}", response_model=QuizOut)
def get_quiz(quiz_id: int, user: UserDep, session: SessionDep) -> QuizOut:
    return service.quiz_out(session, user.id, _quiz(session, user.id, quiz_id))


@router.post("/quizzes/{quiz_id}/answers", response_model=AnswerOut)
def answer(quiz_id: int, body: AnswerIn, user: UserDep, session: SessionDep) -> AnswerOut:
    quiz = _quiz(session, user.id, quiz_id)
    try:
        question, finished, result = service.answer(
            session, user.id, quiz, body.question_id, body.choice
        )
    except service.CultureError as exc:
        raise _error(exc) from exc
    return AnswerOut(question=question, finished=finished, result=result)


@router.put("/questions/{question_id}/rating", response_model=RatingOut)
def rate(question_id: int, body: RatingIn, user: UserDep, session: SessionDep) -> RatingOut:
    """Note d'intérêt d'une question déjà servie au compte (CUL-13)."""
    if not service.rate(session, user.id, question_id, body.rating):
        raise HTTPException(status_code=404, detail="Question introuvable")
    return RatingOut(rating=body.rating)


@router.post("/questions/{question_id}/report", response_model=ReportOut)
def report(question_id: int, body: ReportIn, user: UserDep, session: SessionDep) -> ReportOut:
    hidden = service.report(session, user, question_id, body.reason)
    if hidden is None:
        raise HTTPException(status_code=404, detail="Question introuvable")
    return ReportOut(hidden=hidden)
