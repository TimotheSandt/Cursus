"""Routes de la révision menée par l'assistant (ASR-*)."""

from collections.abc import Callable
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai import pool
from app.ai.base import AIError, Provider
from app.ai.options import RoleIn
from app.ai.routes import (
    AI_FAILURE_STATUS,
    FactoryDep,
    RoleOut,
    SettingsDep,
    ai_failure,
    check_use_choice,
    get_provider,
    require_provider,
    use_provider,
)
from app.auth.routes import UserDep
from app.coach import extras, service
from app.coach.service import CoachError, Pace, Result
from app.config import Settings
from app.courses import coauthors, grading
from app.courses import service as courses
from app.courses.service import get_course
from app.db import get_session
from app.models import CoachSession, CoachTurn, Course, CourseLevel, Lesson, Module, User
from app.profile.routes import NoteOut, note_out
from app.usage import meter

router = APIRouter(prefix="/api")

SessionDep = Annotated[Session, Depends(get_session)]
CoachAI = Callable[[Course, CoachSession | None], Provider]


def _coach_ai(
    user: UserDep,
    session: SessionDep,
    settings: SettingsDep,
    factory: FactoryDep,
    main: Annotated[Provider, Depends(get_provider)],
) -> CoachAI:
    """IA d'une séance : celle choisie dans la discussion, sinon celle des réglages pour la
    révision (la même pour un cours ou un cours « Révision d'examen »), sinon l'IA
    principale."""

    def pick(course: Course, coach: CoachSession | None) -> Provider:
        if coach is not None and coach.ai_payer_id is not None:
            lent = _lent_ai(session, settings, factory, user.id, coach)
            if lent is not None:
                return lent
        chosen = _chosen(coach) if coach is not None else None
        provider = use_provider(main, ("coach",), chosen, session, settings, user, factory)
        return require_provider(provider)

    return pick


def _is_author(session: Session, course: Course, user_id: int) -> bool:
    """Les IA prêtées à un cours ne servent qu'à ses auteurs, jamais à ses lecteurs."""
    return courses.can_write(courses.role(session, course, user_id))


def _lent_ai(
    session: Session,
    settings: Settings,
    factory: Callable[[], Session],
    user_id: int,
    coach: CoachSession,
) -> Provider | None:
    """Cours à plusieurs auteurs : IA de l'auteur dont c'est le tour, la même pendant toute la
    séance. Si elle n'est plus prêtée, celle de l'auteur suivant la remplace ; None : aucune."""
    assert coach.ai_payer_id is not None
    course = session.get(Course, coach.course_id)
    if course is None or not _is_author(session, course, user_id):  # il n'est plus auteur
        coach.ai_payer_id = None
        session.commit()
        return None
    turns = coauthors.Turns(settings, factory, coach.course_id, user_id)
    ai = turns.ai_of(session, coach.ai_payer_id)
    if ai is None:
        turn = turns.reserve(session, {coach.ai_payer_id})
        coach.ai_payer_id = turn.user_id if turn is not None else None
        session.commit()
        ai = turn.ai if turn is not None else None
    return ai.main if ai is not None else None


CoachAIDep = Annotated[CoachAI, Depends(_coach_ai)]


def _chosen(coach: CoachSession) -> RoleIn | None:
    if coach.ai_connection_id is None:
        return None
    return RoleIn(connection_id=coach.ai_connection_id, model=coach.ai_model)


class CoachStartIn(BaseModel):
    level_id: int | None = None
    # Petit chapitre (section) du chapitre `level_id` ; None : tout le chapitre.
    module_id: int | None = None
    pace: Pace = "normal"
    # Consigne de départ (plusieurs lignes possibles).
    goal: str = Field(default="", max_length=3000)
    # Le point de départ sur tout le cours (échange + petit test, bilan repris par chaque
    # séance) ; faux : une séance de révision de la partie donnée.
    point: bool = False
    # IA de la séance, une des IA de secours du compte ; None : celle des réglages.
    ai: RoleIn | None = None


class CoachAIIn(BaseModel):
    # None : revenir à l'IA des réglages.
    ai: RoleIn | None = None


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


class MiniResultIn(BaseModel):
    # Réponse choisie à chaque question du test, dans l'ordre (texte du choix pour un QCM) : le
    # serveur corrige lui-même. Un nombre de réponses différent (test réécrit) est refusé.
    answers: list[Annotated[str, StringConstraints(max_length=500)]] = Field(max_length=50)


class PlanItemOut(BaseModel):
    lesson_id: int
    title: str
    priority: str
    # Poids du point et niveau actuel de l'élève dessus (« important » / « a_voir » pour un
    # plan d'avant ces champs).
    importance: str = "important"
    level: str = "a_voir"
    # Où se trouve le point : « grand chapitre › petit chapitre ».
    where: str = ""
    reason: str
    covered: bool


class MiniOut(BaseModel):
    """Mini cours de révision : blocs de la leçon condensée, puis le test qui résume tout."""

    title: str
    blocks: list[dict[str, Any]]
    test: list[dict[str, Any]]
    # Meilleur score du test : {correct, total} ; None avant le premier essai.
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
    module_id: int | None
    # « seance » ou « point » (le point de départ sur tout le cours).
    kind: str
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
    # Point : bilan de l'élève sur tout le cours ; séance : celui du dernier point fait.
    assessment: str | None
    # Niveau actuel sur la partie révisée (mis à jour par l'IA au fil des réponses).
    level_now: str | None
    plan: list[PlanItemOut]
    sheet: str | None
    sheet_doc: extras.SheetDoc | None
    mini: MiniOut | None
    # IA choisie dans la discussion ; None : celle des réglages.
    ai: RoleOut | None
    # Cours à plusieurs auteurs : pseudo de l'auteur dont l'IA mène la séance (None : la sienne).
    ai_by: str | None = None
    turns: list[CoachTurnOut]


class MiniResultOut(BaseModel):
    correct: int
    total: int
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
    module = session.get(Module, c.module_id) if c.module_id else None
    total = len(service.scope_lessons(course, level, c.module_id))
    return {
        "id": c.id,
        "course_id": c.course_id,
        "level_id": c.level_id,
        "module_id": c.module_id,
        "kind": c.kind,
        "scope": "Point de départ" if c.kind == "point" else service.scope_title(level, module),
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


def _where(lesson: Lesson) -> str:
    """« Chapitre › petit chapitre » d'un point du plan (deux points peuvent avoir le même
    titre dans deux chapitres)."""
    module = lesson.module
    level = module.course_level
    return f"{level.title} › {module.title}" if level is not None else module.title


def _out(session: Session, c: CoachSession) -> CoachOut:
    found = {
        le.id: le
        for le in session.scalars(
            select(Lesson).where(Lesson.id.in_([i["lesson_id"] for i in c.plan or []]))
        )
    }
    plan = [
        PlanItemOut(
            **item,
            title=found[item["lesson_id"]].title,
            where=_where(found[item["lesson_id"]]),
            covered=item["lesson_id"] in c.covered,
        )
        for item in c.plan or []
        if item["lesson_id"] in found
    ]
    mini = (
        MiniOut(
            title=c.mini["title"],
            blocks=c.mini["blocks"],
            test=c.mini["test"],
            best=c.mini.get("best"),
        )
        if c.mini
        else None
    )
    return CoachOut(
        **_summary(session, c),
        covered_ids=c.covered,
        assessment=c.assessment
        if c.kind == "point"
        else (
            p.assessment if (p := service.latest_point(session, c.user_id, c.course_id)) else None
        ),
        level_now=c.level_now,
        plan=plan,
        sheet=c.sheet,
        sheet_doc=extras.stored_sheet(c),
        mini=mini,
        ai=(
            RoleOut(connection_id=c.ai_connection_id, model=c.ai_model)
            if c.ai_connection_id is not None
            else None
        ),
        ai_by=payer.username
        if c.ai_payer_id not in (None, c.user_id) and (payer := session.get(User, c.ai_payer_id))
        else None,
        turns=[_turn(t) for t in c.turns],
    )


def _owned(session: Session, user_id: int, coach_id: int) -> CoachSession:
    found = service.get_session_of(session, user_id, coach_id)
    if found is None:
        raise HTTPException(status_code=404, detail="Séance introuvable")
    return found


def _provider(session: Session, ai: CoachAI, coach: CoachSession) -> Provider:
    course = session.get(Course, coach.course_id)
    assert course is not None
    return ai(course, coach)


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
    course_id: int,
    body: CoachStartIn,
    user: UserDep,
    session: SessionDep,
    settings: SettingsDep,
    factory: FactoryDep,
    ai: CoachAIDep,
) -> CoachReply:
    course = get_course(session, user.id, course_id)
    if course is None:
        raise HTTPException(status_code=404, detail="Cours introuvable")
    if body.point and (body.level_id is not None or body.module_id is not None):
        raise HTTPException(status_code=422, detail="Le point de départ porte sur tout le cours.")
    level = None
    if body.level_id is not None:
        level = session.get(CourseLevel, body.level_id)
        if level is None or level.course_id != course.id:
            raise HTTPException(status_code=404, detail="Niveau introuvable")
    module = None
    if body.module_id is not None:
        module = session.get(Module, body.module_id)
        if module is None or module.kind != "module" or module.level_id is None:
            raise HTTPException(status_code=404, detail="Petit chapitre introuvable")
        if level is None or module.level_id != level.id:
            raise HTTPException(status_code=404, detail="Petit chapitre introuvable")
    choice = check_use_choice(body.ai, session, settings, user) if body.ai is not None else None

    async def begin(provider: Provider | None, payer_id: int | None) -> CoachReply:
        try:
            coach = service.new_session(
                session, user.id, course, level, body.pace, body.goal, body.point, module
            )
        except CoachError as exc:  # rien à réviser dans ce périmètre
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        if choice is not None:
            coach.ai_connection_id = choice.connection_id
            coach.ai_model = choice.model
        coach.ai_payer_id = payer_id
        provider = provider or ai(course, coach)
        try:
            _, remembered = await service.step(session, provider, coach)
        except CoachError as exc:
            session.rollback()
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except AIError as exc:
            session.rollback()
            raise ai_failure(exc, provider, user, "révision avec l'assistant") from exc
        return CoachReply(
            session=_out(session, coach), remembered=[note_out(n) for n in remembered]
        )

    if (
        choice is None
        and _is_author(session, course, user.id)
        and coauthors.shares_ai(session, course.id)
    ):
        # Cours à plusieurs auteurs : une séance = un tour, avec l'IA de l'auteur suivant.
        turns = coauthors.Turns(settings, factory, course.id, user.id)
        tried: set[int] = set()
        while (turn := turns.reserve(session, tried)) is not None:
            done = False
            try:
                reply = await begin(turn.ai.main, turn.user_id)
                done = True
                return reply
            except HTTPException as exc:
                if exc.status_code != AI_FAILURE_STATUS:
                    raise
                tried.add(turn.user_id)
            finally:
                if not done:
                    session.rollback()
                    pool.cancel(session, turn)
    # Séance personnelle : sans IA prêtée, l'élève révise avec la sienne.
    return await begin(None, None)


@router.get("/coach/{coach_id}", response_model=CoachOut)
def get_one(coach_id: int, user: UserDep, session: SessionDep) -> CoachOut:
    return _out(session, _owned(session, user.id, coach_id))


@router.post("/coach/{coach_id}/turns", response_model=CoachReply)
async def play(
    coach_id: int, body: CoachTurnIn, user: UserDep, session: SessionDep, ai: CoachAIDep
) -> CoachReply:
    coach = _owned(session, user.id, coach_id)
    provider = _provider(session, ai, coach)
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
    coach_id: int, body: OpenAnswerIn, user: UserDep, session: SessionDep, ai: CoachAIDep
) -> grading.GradeOut:
    """Correction par l'IA d'une question ouverte posée au dernier tour de la séance."""
    coach = _owned(session, user.id, coach_id)
    provider = _provider(session, ai, coach)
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
    coach_id: int, body: SheetIn, user: UserDep, session: SessionDep, ai: CoachAIDep
) -> CoachOut:
    """Écrit la fiche de révision, ou la modifie selon la demande de l'élève."""
    coach = _owned(session, user.id, coach_id)
    provider = _provider(session, ai, coach)
    try:
        await extras.write_sheet(session, provider, coach, body.request.strip())
    except AIError as exc:
        session.rollback()
        raise ai_failure(exc, provider, user, "fiche de révision") from exc
    return _out(session, coach)


@router.post("/coach/{coach_id}/mini", response_model=CoachOut)
async def new_mini(coach_id: int, user: UserDep, session: SessionDep, ai: CoachAIDep) -> CoachOut:
    """Écrit le mini cours de révision (leçon condensée + test qui résume tout)."""
    coach = _owned(session, user.id, coach_id)
    provider = _provider(session, ai, coach)
    try:
        await extras.new_mini(session, provider, coach)
    except AIError as exc:
        session.rollback()
        raise ai_failure(exc, provider, user, "mini cours de révision") from exc
    return _out(session, coach)


@router.post("/coach/{coach_id}/mini/result", response_model=MiniResultOut)
def mini_result(
    coach_id: int, body: MiniResultIn, user: UserDep, session: SessionDep
) -> MiniResultOut:
    coach = _owned(session, user.id, coach_id)
    try:
        correct, total, best = extras.mini_result(session, coach, body.answers)
    except CoachError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return MiniResultOut(correct=correct, total=total, best=best, session=_out(session, coach))


@router.put("/coach/{coach_id}/ai", response_model=CoachOut)
def set_ai(
    coach_id: int, body: CoachAIIn, user: UserDep, session: SessionDep, settings: SettingsDep
) -> CoachOut:
    """Change l'IA de la séance (une des IA de secours du compte) ; None : celle des
    réglages."""
    coach = _owned(session, user.id, coach_id)
    choice = check_use_choice(body.ai, session, settings, user) if body.ai is not None else None
    coach.ai_connection_id = choice.connection_id if choice is not None else None
    coach.ai_model = choice.model if choice is not None else None
    coach.ai_payer_id = None  # choix de l'élève : sa propre IA
    session.commit()
    return _out(session, coach)


@router.delete("/coach/{coach_id}", status_code=204)
def delete(coach_id: int, user: UserDep, session: SessionDep) -> Response:
    session.delete(_owned(session, user.id, coach_id))
    session.commit()
    return Response(status_code=204)
