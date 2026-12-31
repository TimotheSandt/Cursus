"""Routes de la rédaction de la Culture G (`/api/culture/editor`) : l'administrateur et les
rédacteurs de quiz (`EditorDep`, ADM-10)."""

from dataclasses import asdict
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.routes import FactoryDep
from app.auth.routes import EditorDep
from app.culture import editor, rules, search, service
from app.culture.bank import CHECK_TOKENS, WRITE_TOKENS, estimate
from app.culture.generate import ThemeCode, clean_explanation
from app.culture.routes import CultureAI, CultureAIDep
from app.db import get_session
from app.models import TriviaDaily, TriviaQuestion, User

router = APIRouter(prefix="/api/culture/editor")
SessionDep = Annotated[Session, Depends(get_session)]

PAGE = 20
Day = Annotated[str, Field(pattern=r"^\d{4}-\d{2}-\d{2}$")]


class EditorQuestionOut(BaseModel):
    id: int
    theme: str
    subject: str
    difficulty: int
    kind: Literal["vrai_faux", "qcm"]
    question: str
    choices: list[str]
    correct_index: int
    explanation: str
    topic: str
    human: bool
    hidden: bool
    served: int
    # Ce compte peut la modifier.
    editable: bool


class DraftIn(BaseModel):
    # Vide : pas encore choisi, ou celui que l'IA donnera au sujet nouveau.
    theme: ThemeCode | Literal[""]
    difficulty: int = Field(ge=1, le=3)
    kind: Literal["vrai_faux", "qcm"]
    question: str = Field(max_length=300)
    choices: list[Annotated[str, Field(max_length=120)]] = Field(max_length=4)
    correct_index: int = Field(ge=0, le=3)
    explanation: str = Field(default="", max_length=600)
    subject: str = Field(default="", max_length=120)
    topic: str = Field(default="", max_length=120)
    ai_helped: bool = False


class EditorJobOut(BaseModel):
    kind: editor.JobKind
    status: Literal["running", "done", "failed"]
    questions: list[EditorQuestionOut]
    draft: DraftIn | None
    edits: int | None
    error: str | None


class EditorOut(BaseModel):
    # Défi à préparer, et moment où le premier joueur peut l'ouvrir.
    day: str
    opens_at: datetime
    questions: list[EditorQuestionOut]
    job: EditorJobOut | None
    has_ai: bool
    # Coût d'un lot de questions écrites par l'IA (None : tarif inconnu).
    cost_usd: float | None
    included_usd: float | None


class ArrangeIn(BaseModel):
    day: Day
    before: list[int] = Field(max_length=rules.QUIZ_SIZE)
    question_ids: list[int] = Field(max_length=rules.QUIZ_SIZE)


class AddIn(BaseModel):
    day: Day
    question_ids: list[int] = Field(min_length=1, max_length=rules.QUIZ_SIZE)
    replace: int | None = None


class DrawIn(BaseModel):
    day: Day


class WriteIn(BaseModel):
    theme: ThemeCode | None = None
    subject: str = Field(default="", max_length=120)
    difficulty: int | None = Field(default=None, ge=1, le=3)


class AssistIn(BaseModel):
    kind: Literal["complete", "fix"]
    draft: DraftIn
    edits: int | None = None


class SaveIn(BaseModel):
    draft: DraftIn
    # Question modifiée ; absente : une nouvelle.
    edits: int | None = None
    # Défi où la mettre, à la place de `replace` ; absent : seulement dans la banque.
    day: Day | None = None
    replace: int | None = None


class CategoryOut(BaseModel):
    subject: str
    theme: str
    questions: int


class CategoriesOut(BaseModel):
    # Un sujet porte déjà ce nom.
    exact: bool
    categories: list[CategoryOut]


class EditorPageOut(BaseModel):
    total: int
    questions: list[EditorQuestionOut]


def _error(exc: service.CultureError) -> HTTPException:
    return HTTPException(status_code=exc.status, detail=str(exc))


def _questions(session: Session, user: User, ids: list[int]) -> list[EditorQuestionOut]:
    rows = {
        q.id: q for q in session.scalars(select(TriviaQuestion).where(TriviaQuestion.id.in_(ids)))
    }
    coming = service.reserved(session)
    return [
        EditorQuestionOut(
            id=q.id,
            theme=q.theme,
            subject=q.subject,
            difficulty=q.difficulty,
            kind="qcm" if q.kind == "qcm" else "vrai_faux",
            question=q.question,
            choices=list(q.choices),
            correct_index=q.correct_index,
            explanation=clean_explanation(q.explanation),
            topic=q.topic,
            human=q.human,
            hidden=q.status != "active",
            served=q.served,
            editable=editor.may_edit(q, user.id, user.is_admin, coming),
        )
        for q in (rows[i] for i in ids if i in rows)
    ]


def _job_out(session: Session, user: User) -> EditorJobOut | None:
    job = editor.editor_jobs.get(user.id)
    if job is None:
        return None
    return EditorJobOut(
        kind=job.kind,
        status=job.status,
        questions=_questions(session, user, job.question_ids),
        draft=DraftIn(**asdict(job.draft)) if job.draft is not None else None,
        edits=job.edits,
        error=job.error,
    )


def _out(session: Session, user: User, ai: CultureAI) -> EditorOut:
    day = editor.open_day(session, user.id)
    daily = session.get(TriviaDaily, day)
    questions: list[EditorQuestionOut] = []
    if daily is not None:
        editor.saw_answers(session, day, user.id)
        questions = _questions(session, user, service.active_only(session, daily.question_ids))
    cost, included = None, None
    if ai.writer is not None:
        parts = [(ai.writer, 1, WRITE_TOKENS), (ai.reviewer or ai.writer, 1, CHECK_TOKENS)]
        cost, included = estimate(session, user.id, parts)
    return EditorOut(
        day=day,
        opens_at=editor.opens_at(session, day),
        questions=questions,
        job=_job_out(session, user),
        has_ai=ai.writer is not None,
        cost_usd=cost,
        included_usd=included,
    )


def _right_day(session: Session, user: User, day: str) -> None:
    if day != editor.open_day(session, user.id):
        raise HTTPException(status_code=409, detail=editor.MOVED)


def _edited(session: Session, user: User, question_id: int | None) -> TriviaQuestion | None:
    if question_id is None:
        return None
    question = session.get(TriviaQuestion, question_id)
    if question is None or not editor.may_edit(
        question, user.id, user.is_admin, service.reserved(session)
    ):
        raise HTTPException(status_code=404, detail="Question introuvable")
    return question


@router.get("", response_model=EditorOut)
def get_editor(user: EditorDep, session: SessionDep, ai: CultureAIDep) -> EditorOut:
    return _out(session, user, ai)


@router.put("/daily", response_model=EditorOut)
def arrange_daily(
    body: ArrangeIn, user: EditorDep, session: SessionDep, ai: CultureAIDep
) -> EditorOut:
    """Change l'ordre du défi ou en retire des questions ; vide : tiré au sort."""
    _right_day(session, user, body.day)
    try:
        editor.arrange(session, user.id, body.day, body.before, body.question_ids)
    except service.CultureError as exc:
        raise _error(exc) from exc
    return _out(session, user, ai)


@router.post("/daily/questions", response_model=EditorOut)
async def add_to_daily(
    body: AddIn, user: EditorDep, session: SessionDep, ai: CultureAIDep
) -> EditorOut:
    """Met des questions de la banque dans le défi, à la place d'une autre si demandé."""
    _right_day(session, user, body.day)
    try:
        await editor.add(
            session, user.id, body.day, body.question_ids, body.replace, ai.reviewer or ai.writer
        )
    except service.CultureError as exc:
        raise _error(exc) from exc
    return _out(session, user, ai)


@router.post("/daily/draw", response_model=EditorOut, status_code=202)
async def draw_daily(
    body: DrawIn, user: EditorDep, session: SessionDep, factory: FactoryDep, ai: CultureAIDep
) -> EditorOut:
    """Complète le défi avec des questions de la banque, comme le ferait le tirage du jour."""
    _right_day(session, user, body.day)
    try:
        editor.start(factory, user.id, "draw", ai.writer, ai.reviewer, day=body.day)
    except service.CultureError as exc:
        raise _error(exc) from exc
    return _out(session, user, ai)


@router.post("/write", response_model=EditorOut, status_code=202)
async def write_questions(
    body: WriteIn, user: EditorDep, session: SessionDep, factory: FactoryDep, ai: CultureAIDep
) -> EditorOut:
    """L'IA écrit et vérifie un lot, sur un sujet précis si demandé ; il entre dans la banque et
    le rédacteur y choisit ce qui va dans le défi."""
    subject = " ".join(body.subject.split())
    if subject and len(rules.normalize(subject)) < 2:
        raise HTTPException(status_code=422, detail="Indique un sujet.")
    try:
        editor.start(
            factory,
            user.id,
            "write",
            ai.writer,
            ai.reviewer,
            theme=None if subject else body.theme,
            subject=subject,
            difficulty=body.difficulty,
        )
    except service.CultureError as exc:
        raise _error(exc) from exc
    return _out(session, user, ai)


@router.post("/assist", response_model=EditorOut, status_code=202)
async def assist(
    body: AssistIn, user: EditorDep, session: SessionDep, factory: FactoryDep, ai: CultureAIDep
) -> EditorOut:
    """L'IA remplit ce qui manque à une question (« complete »), ou corrige ses fautes (« fix »).
    Rien n'est enregistré : le rédacteur relit."""
    if len(body.draft.question.strip()) < 8:
        raise HTTPException(status_code=422, detail="Écris d'abord la question.")
    _edited(session, user, body.edits)
    try:
        editor.start(
            factory,
            user.id,
            body.kind,
            ai.writer,
            ai.reviewer,
            draft=editor.Draft(**body.draft.model_dump()),
            edits=body.edits,
        )
    except service.CultureError as exc:
        raise _error(exc) from exc
    return _out(session, user, ai)


@router.post("/save", response_model=EditorOut, status_code=202)
async def save_question(
    body: SaveIn, user: EditorDep, session: SessionDep, factory: FactoryDep, ai: CultureAIDep
) -> EditorOut:
    """Vérifie une question écrite ou modifiée à la main, puis l'enregistre dans la banque, et
    dans le défi si `day` est donné. Refusée, le formulaire revient avec la raison."""
    if body.day is not None:
        _right_day(session, user, body.day)
    edits = _edited(session, user, body.edits)
    draft = editor.Draft(**body.draft.model_dump())
    draft.subject = " ".join(draft.subject.split())
    try:
        editor.validated(draft)
        editor.check_edit(session, draft, edits)
        editor.start(
            factory,
            user.id,
            "save",
            ai.writer,
            ai.reviewer,
            day=body.day,
            draft=draft,
            edits=body.edits,
            replace=body.replace,
        )
    except service.CultureError as exc:
        raise _error(exc) from exc
    return _out(session, user, ai)


@router.delete("/job", status_code=204)
def forget_job(user: EditorDep) -> Response:
    """Le résultat du dernier travail a été lu."""
    editor.editor_jobs.forget(user.id)
    return Response(status_code=204)


@router.get("/categories", response_model=CategoriesOut)
def find_categories(
    user: EditorDep, session: SessionDep, q: Annotated[str, Query(max_length=120)] = ""
) -> CategoriesOut:
    """Sujets existants où ranger une question, pour ne pas en créer un presque identique."""
    exact, found = editor.categories(session, user.id, q)
    return CategoriesOut(exact=exact, categories=[CategoryOut(**asdict(c)) for c in found])


@router.get("/questions", response_model=EditorPageOut)
def find_questions(
    user: EditorDep,
    session: SessionDep,
    mine: bool = False,
    theme: str = "",
    q: Annotated[str, Query(max_length=200)] = "",
    offset: Annotated[int, Query(ge=0)] = 0,
) -> EditorPageOut:
    """Questions de la banque, sans les sujets personnels ; `mine` : écrites à la main par ce
    compte, même retirées."""
    where = editor.not_personal(session)
    if mine:
        where = [TriviaQuestion.created_by == user.id, TriviaQuestion.ai == ""]
    else:
        where.append(TriviaQuestion.status == "active")
    if theme:
        where.append(TriviaQuestion.theme == theme)
    total, page = search.questions(session, "", "", q, offset, PAGE, where)
    return EditorPageOut(total=total, questions=_questions(session, user, [r.id for r in page]))
