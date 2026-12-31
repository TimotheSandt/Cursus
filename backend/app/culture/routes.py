"""Routes de la culture générale (`/api/culture`)."""

import asyncio
from dataclasses import dataclass
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

from app.ai.base import Provider
from app.ai.routes import AccountAIDep, FactoryDep
from app.auth.routes import SharerDep, UserDep
from app.culture import bank, contribute, jobs, service
from app.culture.schemas import (
    AnswerIn,
    AnswerOut,
    BankIn,
    BankJobOut,
    BankOptionOut,
    BankOut,
    ContributeIn,
    CultureOverview,
    InterestingListOut,
    PreparationOut,
    QuizIn,
    QuizOut,
    RatingIn,
    RatingOut,
    ReportIn,
    ReportOut,
    SubjectsOut,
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
    out = service.overview(session, user.id, ai.writer is not None)
    preparation = jobs.preparations.pending(user.id)
    if preparation is not None:
        out.preparing = _preparation_out(preparation)
    return out


def _preparation_out(p: jobs.Preparation) -> PreparationOut:
    status: Literal["running", "done", "failed"] = "running"
    if not p.running:
        status = "failed" if p.error else "done"
    return PreparationOut(
        preparation_id=p.id,
        status=status,
        kind=p.kind,
        theme=p.theme,
        subject=p.subject,
        quiz_id=p.quiz_id,
        error=p.error[1] if p.error else None,
    )


@router.post(
    "/quizzes",
    response_model=QuizOut | PreparationOut,
    status_code=201,
    responses={202: {"model": PreparationOut, "description": "Partie en préparation"}},
)
async def create_quiz(
    body: QuizIn,
    user: UserDep,
    session: SessionDep,
    factory: FactoryDep,
    ai: CultureAIDep,
    response: Response,
) -> QuizOut | PreparationOut:
    """Nouvelle partie de 10 questions. L'IA du compte n'écrit des questions que s'il en
    manque de jamais vues dans la banque commune. Prête en quelques secondes, la partie est
    renvoyée (201) ; sinon elle continue en arrière-plan (202, à suivre avec
    `GET /preparations/{id}`)."""
    subject = " ".join(body.subject.split())
    preparation = jobs.preparations.running(user.id)
    if preparation is None:
        preparation = jobs.start(
            factory,
            user.id,
            body.kind,
            body.theme,
            subject,
            ai.writer,
            ai.reviewer,
            body.difficulty,
        )
    elif not preparation.same_request(body.kind, body.theme, subject, body.difficulty):
        raise HTTPException(
            status_code=409, detail="Une autre partie se prépare déjà : attends qu'elle soit prête."
        )
    if preparation.task is not None:
        # asyncio.wait n'arrête pas la tâche à la fin du délai.
        await asyncio.wait({preparation.task}, timeout=jobs.WAIT)
    if preparation.error is not None:
        preparation.seen = True
        status, detail = preparation.error
        raise HTTPException(status_code=status, detail=detail)
    if preparation.quiz_id is None:
        response.status_code = 202
        return _preparation_out(preparation)
    return service.quiz_out(session, user.id, _quiz(session, user.id, preparation.quiz_id))


@router.get("/preparations/{preparation_id}", response_model=PreparationOut)
def get_preparation(preparation_id: str, user: UserDep) -> PreparationOut:
    found = jobs.preparations.get(user.id, preparation_id)
    if found is None:
        raise HTTPException(
            status_code=404, detail="La préparation a été interrompue : relance la partie."
        )
    found.seen = found.error is not None
    return _preparation_out(found)


def _bank_job_out(job: bank.BankJob) -> BankJobOut:
    return BankJobOut(
        kind=job.kind,
        theme=job.theme,
        subject=job.subject,
        count=job.count,
        status=job.status,
        step=job.step,
        reused=job.reused,
        added=job.added,
        sources=job.sources,
        error=job.error,
    )


@router.get("/bank", response_model=BankOut)
def get_bank(user: UserDep, session: SessionDep, ai: CultureAIDep) -> BankOut:
    """Remplissage de la banque lancé par le compte, et coût estimé d'un nouveau (CUL-15)."""
    job = bank.bank_jobs.get(user.id)
    return BankOut(
        options=[bank.option(session, user.id, ai.writer, ai.reviewer, n) for n in bank.COUNTS]
        if ai.writer
        else [],
        job=_bank_job_out(job) if job else None,
        contribute=contribute.enabled(session, user.id),
    )


@router.put("/bank/contribution", status_code=204)
def set_contribution(body: ContributeIn, user: UserDep, session: SessionDep) -> None:
    """Active ou coupe l'écriture régulière de questions pour tous avec l'IA du compte."""
    contribute.set_enabled(session, user.id, body.on)


@router.get("/bank/cost", response_model=BankOptionOut)
def bank_cost(
    count: Annotated[int, Query(ge=12, le=10_000)],
    user: UserDep,
    session: SessionDep,
    ai: CultureAIDep,
) -> BankOptionOut:
    """Coût estimé d'un nombre de questions choisi librement (CUL-20)."""
    if ai.writer is None:
        raise HTTPException(status_code=503, detail="Ajoute une IA dans Réglages.")
    return bank.option(session, user.id, ai.writer, ai.reviewer, count)


@router.get("/subjects", response_model=SubjectsOut)
def search_subjects(
    user: UserDep, session: SessionDep, q: Annotated[str, Query(max_length=120)] = ""
) -> SubjectsOut:
    """Cherche parmi les sujets précis qui existent déjà (CUL-21)."""
    return service.search_subjects(session, user.id, q)


@router.post("/bank", response_model=BankJobOut, status_code=202)
async def fill_bank(
    body: BankIn, user: SharerDep, factory: FactoryDep, ai: CultureAIDep
) -> BankJobOut:
    """Ajoute des questions à la banque commune, en arrière-plan, avec l'IA du compte. Pour un
    sujet précis, reprend d'abord les questions déjà écrites qui conviennent."""
    try:
        job = bank.start(
            factory,
            user.id,
            body.kind,
            body.theme,
            body.subject,
            body.count,
            ai.writer,
            ai.reviewer,
        )
    except service.CultureError as exc:
        raise _error(exc) from exc
    return _bank_job_out(job)


@router.post("/bank/stop", response_model=BankJobOut)
async def stop_bank(user: UserDep) -> BankJobOut:
    """Arrête le remplissage du compte ; les questions déjà enregistrées restent."""
    job = bank.bank_jobs.get(user.id)
    if job is None:
        raise HTTPException(status_code=404, detail="Aucune écriture de questions en cours")
    await bank.stop(job)
    return _bank_job_out(job)


@router.delete("/bank/report", status_code=204)
def dismiss_bank_report(user: UserDep) -> None:
    """Le bilan du dernier remplissage a été lu."""
    bank.bank_jobs.forget(user.id)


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


@router.get("/questions/interesting", response_model=InterestingListOut)
def interesting(
    user: UserDep,
    session: SessionDep,
    q: Annotated[str, Query(max_length=120)] = "",
    theme: Annotated[str, Query(max_length=20)] = "",
    limit: Annotated[int, Query(ge=1, le=10_000)] = 20,
) -> InterestingListOut:
    """Questions que le compte a notées « intéressant », avec leurs réponses (CUL-28)."""
    return service.interesting(session, user.id, q, theme, limit)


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
