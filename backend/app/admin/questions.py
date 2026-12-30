"""Banque de Culture G vue par l'administrateur (ADM-09) : tous les sujets, leur rangement et
toutes les questions avec leur réponse, sans jouer."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.admin.service import log
from app.ai.routes import AccountAIDep, FactoryDep
from app.auth.routes import AdminDep
from app.culture import review, rules, subjects
from app.culture.bank import estimate
from app.culture.generate import ThemeCode, clean_explanation
from app.culture.themes import THEMES
from app.db import get_session
from app.models import TriviaQuestion, TriviaReport, TriviaSubject, TriviaSubjectMove

router = APIRouter(prefix="/api/admin")
SessionDep = Annotated[Session, Depends(get_session)]

PAGE = 50
MAX_MOVES = 30


class ThemeCountOut(BaseModel):
    code: str
    label: str
    icon: str
    # Questions générales actives, et retirées.
    questions: int
    hidden: int


class OtherNameOut(BaseModel):
    key: str
    name: str


class AdminSubjectOut(BaseModel):
    key: str
    name: str
    theme: str
    parent_key: str | None
    # Faux : d'avant le rangement, pas encore placé par l'IA.
    sorted: bool
    personal: bool
    locked: bool
    questions: int
    hidden: int
    other_names: list[OtherNameOut]


class MoveOut(BaseModel):
    id: int
    text: str


class ProposalOut(BaseModel):
    number: int
    kind: Literal["sort", "move", "merge", "rename"]
    text: str


class ReviewOut(BaseModel):
    status: Literal["running", "done", "failed"]
    proposals: list[ProposalOut]
    error: str | None


class SubjectTreeOut(BaseModel):
    themes: list[ThemeCountOut]
    subjects: list[AdminSubjectOut]
    # Derniers déplacements faits par l'IA, annulables.
    moves: list[MoveOut]
    review: ReviewOut | None
    # Coût d'une vérification (None : tarif inconnu) ; `has_ai` : l'administrateur a une IA.
    has_ai: bool
    cost_usd: float | None
    included_usd: float | None


class SubjectIn(BaseModel):
    """Champs absents : inchangés."""

    key: str = Field(max_length=120)
    name: str | None = Field(default=None, max_length=120)
    theme: ThemeCode | None = None
    # Vide : directement sous le thème.
    parent_key: str | None = Field(default=None, max_length=120)
    personal: bool | None = None


class KeyIn(BaseModel):
    key: str = Field(max_length=120)


class AcceptIn(BaseModel):
    numbers: list[int]


class BankQuestionOut(BaseModel):
    id: int
    theme: str
    subject: str
    difficulty: int
    question: str
    choices: list[str]
    correct_index: int
    explanation: str
    hidden: bool
    served: int
    reports: int
    ai: str


class BankPageOut(BaseModel):
    total: int
    questions: list[BankQuestionOut]


def _review_out() -> ReviewOut | None:
    job = review.current.job
    if job is None:
        return None
    return ReviewOut(
        status=job.status,
        proposals=[
            ProposalOut(number=n, kind=p.kind, text=p.text) for n, p in enumerate(job.proposals)
        ],
        error=job.error,
    )


def _tree(session: Session, admin_id: int, ai: AccountAIDep) -> SubjectTreeOut:
    bank = subjects.Bank(session)
    general: dict[tuple[str, str], int] = {}
    hidden: dict[str, int] = {}
    q = TriviaQuestion
    for theme, key, status, n in session.execute(
        select(q.theme, q.subject_key, q.status, func.count()).group_by(
            q.theme, q.subject_key, q.status
        )
    ):
        if not key:
            general[theme, status] = n
        elif status == "hidden":
            canonical = bank.tree.canonical(key)
            hidden[canonical] = hidden.get(canonical, 0) + n
    out = []
    # Avec les sujets dont toutes les questions ont été retirées.
    for key in dict.fromkeys([*bank.keys(), *hidden]):
        row = bank.tree.get(key)
        out.append(
            AdminSubjectOut(
                key=key,
                name=bank.name(key) or subjects.known_name(session, key),
                theme=bank.theme(key),
                parent_key=row.parent_key if row else None,
                sorted=row is not None,
                personal=row is not None and row.personal,
                locked=row is not None and row.locked,
                questions=len(bank.own(key)),
                hidden=hidden.get(key, 0),
                other_names=[OtherNameOut(key=a.key, name=a.name) for a in bank.tree.aliases(key)],
            )
        )
    out.sort(key=lambda s: rules.normalize(s.name))
    moves = session.scalars(
        select(TriviaSubjectMove).order_by(TriviaSubjectMove.id.desc()).limit(MAX_MOVES)
    )
    labels = {t.code: t.label for t in THEMES}

    def where(theme: str, parent: str | None) -> str:
        name = bank.name(bank.tree.canonical(parent)) if parent else None
        return f"{labels.get(theme, theme)} › {name}" if name else labels.get(theme, theme)

    cost, included = None, None
    if ai is not None:
        size = review.tokens(len(review.shown_keys(bank)))
        cost, included = estimate(session, admin_id, [(ai.main, 1, size)])
    return SubjectTreeOut(
        themes=[
            ThemeCountOut(
                code=t.code,
                label=t.label,
                icon=t.icon,
                questions=general.get((t.code, "active"), 0),
                hidden=general.get((t.code, "hidden"), 0),
            )
            for t in THEMES
        ],
        subjects=out,
        moves=[
            MoveOut(
                id=m.id,
                text=f"« {bank.name(bank.tree.canonical(m.key)) or m.key} » : "
                f"{where(m.from_theme, m.from_parent)} → {where(m.to_theme, m.to_parent)}",
            )
            for m in moves
        ],
        review=_review_out(),
        has_ai=ai is not None,
        cost_usd=cost,
        included_usd=included,
    )


@router.get("/subjects", response_model=SubjectTreeOut)
def list_subjects(admin: AdminDep, session: SessionDep, ai: AccountAIDep) -> SubjectTreeOut:
    return _tree(session, admin.id, ai)


@router.put("/subjects", response_model=SubjectTreeOut)
def update_subject(
    body: SubjectIn, admin: AdminDep, session: SessionDep, ai: AccountAIDep
) -> SubjectTreeOut:
    """Renomme ou range un sujet à la main : l'IA ne le déplacera plus."""
    bank = subjects.Bank(session)
    tree = bank.tree
    key = tree.canonical(body.key)
    if key not in bank.keys():
        raise HTTPException(status_code=404, detail="Sujet introuvable")
    row = tree.get(key) or subjects.add(
        session, tree, bank.name(key) or key, bank.theme(key), False
    )
    if body.personal is not None:
        subjects.set_personal(tree, row, body.personal)
    if body.theme is not None or body.parent_key is not None:
        parent = row.parent_key if body.parent_key is None else body.parent_key or None
        if parent is not None and tree.get(parent) is None and parent in bank.keys():
            subjects.add(session, tree, bank.name(parent) or parent, bank.theme(parent), False)
        if not subjects.place(tree, row, body.theme or row.theme, parent):
            raise HTTPException(
                status_code=409,
                detail="Impossible à cet endroit : trop de niveaux, sujet personnel, ou sujet "
                "rangé sous lui-même.",
            )
    if body.name is not None:
        if len(rules.normalize(body.name)) < 2:
            raise HTTPException(status_code=422, detail="Indique un nom.")
        row = subjects.rename(session, tree, row, body.name)
    row.locked = True
    log(session, f"Sujet de Culture G « {row.name} » rangé à la main")
    session.commit()
    return _tree(session, admin.id, ai)


@router.post("/subjects/detach", response_model=SubjectTreeOut)
def detach_subject(
    body: KeyIn, admin: AdminDep, session: SessionDep, ai: AccountAIDep
) -> SubjectTreeOut:
    """Un autre nom redevient un sujet à part."""
    row = session.get(TriviaSubject, body.key)
    if row is None or row.alias_of is None:
        raise HTTPException(status_code=404, detail="Nom introuvable")
    subjects.detach(session, row)
    log(session, f"Sujet de Culture G « {row.name} » séparé")
    session.commit()
    return _tree(session, admin.id, ai)


@router.post("/subjects/moves/{move_id}/undo", response_model=SubjectTreeOut)
def undo_move(
    move_id: int, admin: AdminDep, session: SessionDep, ai: AccountAIDep
) -> SubjectTreeOut:
    move = session.get(TriviaSubjectMove, move_id)
    if move is None:
        raise HTTPException(status_code=404, detail="Déplacement introuvable")
    subjects.undo(session, move)
    session.commit()
    return _tree(session, admin.id, ai)


@router.post("/subjects/review", response_model=ReviewOut, status_code=202)
async def start_review(admin: AdminDep, factory: FactoryDep, ai: AccountAIDep) -> ReviewOut:
    """L'IA relit tout le rangement, en arrière-plan ; rien n'est appliqué."""
    if ai is None:
        raise HTTPException(status_code=503, detail="Ajoute une IA dans Réglages.")
    review.start(factory, admin.id, ai.main)
    out = _review_out()
    assert out is not None
    return out


@router.post("/subjects/review/accept", response_model=SubjectTreeOut)
def accept_review(
    body: AcceptIn, admin: AdminDep, session: SessionDep, ai: AccountAIDep
) -> SubjectTreeOut:
    """Applique les changements choisis ; aucun : ferme la relecture."""
    job = review.current.job
    if job is None or job.status == "running":
        raise HTTPException(status_code=409, detail="Aucune vérification à appliquer.")
    if done := review.accept(session, body.numbers):
        log(session, f"Rangement de la Culture G vérifié : {done} changement(s)")
    session.commit()
    review.current.job = None
    return _tree(session, admin.id, ai)


@router.get("/questions", response_model=BankPageOut)
def list_questions(
    _: AdminDep,
    session: SessionDep,
    theme: str = "",
    subject: str = "",
    q: Annotated[str, Query(max_length=200)] = "",
    offset: Annotated[int, Query(ge=0)] = 0,
) -> BankPageOut:
    """Questions d'un sujet (`subject`), générales d'un thème (`theme`), ou de toute la banque ;
    `q` : cherche dans la question, les choix et l'explication."""
    stmt = select(TriviaQuestion).order_by(TriviaQuestion.id.desc())
    if subject:
        stmt = stmt.where(subjects.on_subject(session, subject))
    elif theme:
        stmt = stmt.where(TriviaQuestion.theme == theme, TriviaQuestion.subject_key == "")
    if words := rules.normalize(q).split():
        # Sans accents ni majuscules : comparé ici, pas en base (colonnes utiles seulement).
        texts = session.execute(
            stmt.with_only_columns(
                TriviaQuestion.id,
                TriviaQuestion.question,
                TriviaQuestion.subject,
                TriviaQuestion.explanation,
                TriviaQuestion.choices,
            )
        )
        found = []
        for qid, question, about, explanation, choices in texts:
            text = rules.normalize(" ".join([question, about, explanation, *choices]))
            if all(w in text for w in words):
                found.append(qid)
        total = len(found)
        stmt = stmt.where(TriviaQuestion.id.in_(found[offset : offset + PAGE]))
    else:
        count = stmt.with_only_columns(func.count(), maintain_column_froms=True).order_by(None)
        total = session.scalar(count) or 0
        stmt = stmt.offset(offset).limit(PAGE)
    page = list(session.scalars(stmt))
    reports = {
        qid: n
        for qid, n in session.execute(
            select(TriviaReport.question_id, func.count())
            .where(TriviaReport.question_id.in_([r.id for r in page]))
            .group_by(TriviaReport.question_id)
        )
    }
    return BankPageOut(
        total=total,
        questions=[
            BankQuestionOut(
                id=r.id,
                theme=r.theme,
                subject=r.subject,
                difficulty=r.difficulty,
                question=r.question,
                choices=list(r.choices),
                correct_index=r.correct_index,
                explanation=clean_explanation(r.explanation),
                hidden=r.status == "hidden",
                served=r.served,
                reports=reports.get(r.id, 0),
                ai=r.ai,
            )
            for r in page
        ],
    )
