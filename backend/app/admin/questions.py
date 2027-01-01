"""Banque de Culture G vue par l'administrateur (ADM-09) : tous les sujets, leur rangement et
toutes les questions avec leur réponse, sans jouer."""

from collections.abc import Sequence
from typing import Annotated, Literal, Self

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.admin import service
from app.admin.service import log
from app.ai.routes import AccountAIDep, FactoryDep
from app.auth.routes import AdminDep
from app.culture import doubles, lots, pairs, review, rules, search, subjects, tagging, twins
from app.culture.bank import estimate
from app.culture.generate import ThemeCode, clean_explanation
from app.culture.themes import THEMES
from app.db import get_session
from app.models import TriviaQuestion, TriviaReport, TriviaSubject, TriviaSubjectMove, TriviaTwin

router = APIRouter(prefix="/api/admin")
SessionDep = Annotated[Session, Depends(get_session)]

PAGE = 50
PAIRS_PAGE = 20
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


class TaggingOut(BaseModel):
    status: Literal["running", "failed"]
    done: int
    total: int
    # Relance ou IA de secours en cours de route (CUL-32).
    note: str | None
    error: str | None


class DoublesOut(BaseModel):
    status: Literal["running", "done", "failed"]
    step: Literal["tags", "compare"]
    done: int
    total: int
    retired: int
    linked: int
    waiting: int
    note: str | None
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
    # Questions en service sans tags, coût pour leur en donner, et travail en cours (CUL-30).
    untagged: int
    tags_cost_usd: float | None
    tags_included_usd: float | None
    tagging: TaggingOut | None
    # Questions en service, celles jamais comparées aux autres (CUL-31), coût au plus, et travail.
    in_service: int
    uncompared: int
    doubles_cost_usd: float | None
    doubles_included_usd: float | None
    doubles: DoublesOut | None
    # Groupes à décider, et confiance à partir de laquelle l'IA agit d'office (None : jamais).
    pairs_waiting: int
    doubles_auto: int | None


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
    human: bool
    tags: list[str]
    # Retirée comme double : la question en service qui dit la même chose.
    twin: str | None
    # Confiance de l'IA dans ce double ; None : trouvé d'après les mots.
    confidence: int | None


class PairOut(BaseModel):
    id: int
    confidence: int
    identical: bool
    # Celle que l'IA propose de retirer (la moins jouée), et l'autre.
    double_id: int
    kept_id: int


class GroupOut(BaseModel):
    """Questions qui se ressemblent, et les paires à décider entre elles."""

    questions: list[BankQuestionOut]
    pairs: list[PairOut]


class PairsOut(BaseModel):
    total: int
    groups: list[GroupOut]


class PairsIn(BaseModel):
    # None : toutes celles qui attendent.
    ids: list[int] | None = Field(default=None, max_length=1000)
    decision: pairs.Decision
    # Seulement les paires de cette question ; c'est elle que « retire » retire.
    question_id: int | None = None

    @model_validator(mode="after")
    def _one_question(self) -> Self:
        if self.decision == "retire" and self.question_id is None:
            raise ValueError("Indique la question à retirer.")
        return self


class AutoIn(BaseModel):
    confidence: int | None = Field(ge=0, le=100)


class DeleteIn(BaseModel):
    ids: list[int] = Field(min_length=1, max_length=PAGE)


class BankPageOut(BaseModel):
    total: int
    # Au même endroit, avec la même recherche : en service, et retirées.
    active: int
    hidden: int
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


def _tagging_out() -> TaggingOut | None:
    job = tagging.current.job
    if job is None:
        return None
    return TaggingOut(
        status=job.status, done=job.done, total=job.total, note=job.note, error=job.error
    )


def _doubles_out() -> DoublesOut | None:
    job = doubles.current.job
    if job is None:
        return None
    return DoublesOut(
        status=job.status,
        step=job.step,
        done=job.done,
        total=job.total,
        retired=job.retired,
        linked=job.linked,
        waiting=job.waiting,
        note=job.note,
        error=job.error,
    )


def _tree(session: Session, admin_id: int, ai: AccountAIDep) -> SubjectTreeOut:
    bank = subjects.Bank(session)
    general: dict[tuple[str, str], int] = {}
    hidden: dict[str, int] = {}
    q = TriviaQuestion
    for theme, key, status, n in session.execute(
        select(q.theme, q.subject_key, q.status, func.count())
        .where(q.deleted.is_(False))
        .group_by(q.theme, q.subject_key, q.status)
    ):
        if not key:
            state = "active" if status == "active" else "hidden"
            general[theme, state] = general.get((theme, state), 0) + n
        elif status != "active":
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
    untagged = tagging.untagged(session)
    tags_cost, tags_included = None, None
    uncompared = doubles.waiting(session)
    doubles_cost, doubles_included = None, None
    if ai is not None:
        writer = ai.light or ai.main
        tags = (writer, lots.calls(untagged, tagging.BATCH), tagging.TOKENS)
        tags_cost, tags_included = estimate(session, admin_id, [tags])
        calls = lots.calls(uncompared, doubles.BATCH)
        compared = (ai.review or ai.main, calls, doubles.TOKENS)
        doubles_cost, doubles_included = estimate(session, admin_id, [tags, compared])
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
        untagged=untagged,
        tags_cost_usd=tags_cost,
        tags_included_usd=tags_included,
        tagging=_tagging_out(),
        in_service=doubles.in_service(session),
        uncompared=uncompared,
        doubles_cost_usd=doubles_cost,
        doubles_included_usd=doubles_included,
        doubles=_doubles_out(),
        pairs_waiting=len(pairs.groups(session)),
        doubles_auto=twins.auto_level(session),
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


@router.post("/question-tags", response_model=TaggingOut, status_code=202)
async def start_tagging(admin: AdminDep, factory: FactoryDep, ai: AccountAIDep) -> TaggingOut:
    """Donne des tags aux questions qui n'en ont pas, en arrière-plan (CUL-30)."""
    if ai is None:
        raise HTTPException(status_code=503, detail="Ajoute une IA dans Réglages.")
    if doubles.running():
        raise HTTPException(status_code=409, detail="La recherche des doubles donne déjà des tags.")
    tagging.start(factory, admin.id, ai.light or ai.main)
    out = _tagging_out()
    assert out is not None
    return out


@router.post("/question-doubles", response_model=DoublesOut, status_code=202)
async def start_doubles(admin: AdminDep, factory: FactoryDep, ai: AccountAIDep) -> DoublesOut:
    """Compare les questions en banque entre elles, en arrière-plan (CUL-31)."""
    if ai is None:
        raise HTTPException(status_code=503, detail="Ajoute une IA dans Réglages.")
    if tagging.running():
        raise HTTPException(status_code=409, detail="Attends que les tags soient donnés.")
    doubles.start(factory, admin.id, ai.light or ai.main, ai.review or ai.main)
    out = _doubles_out()
    assert out is not None
    return out


def _twins_of(session: Session, page: Sequence[TriviaQuestion]) -> dict[int, str]:
    """Pour chaque double de la page, la question gardée. Un même `fact` réunit aussi des questions
    d'une autre forme : seule une question de même forme explique le retrait, la plus proche."""
    doubles_ = [r for r in page if r.status == twins.SET_ASIDE and r.fact]
    q = TriviaQuestion
    stmt = select(q).where(q.fact.in_({d.fact for d in doubles_}), q.status == "active")
    kept = session.scalars(stmt.order_by(q.served.desc(), q.id)).all()
    found: dict[int, str] = {}
    for d in doubles_:
        same = [k for k in kept if k.fact == d.fact and k.kind == d.kind]
        # Quasi identique d'après les mots, sinon d'après l'IA.
        if best := next((k for k in same if twins.identical(d, k)), next(iter(same), None)):
            found[d.id] = best.question
    return found


def _shown(session: Session, page: Sequence[TriviaQuestion]) -> list[BankQuestionOut]:
    twin = _twins_of(session, page)
    ids = [r.id for r in page]
    q, t, r_ = TriviaQuestion, TriviaTwin, TriviaReport
    sure: dict[int, int] = {}
    stmt = select(t.question_id, t.confidence, q.question).join(q, q.id == t.kept_id)
    for qid, confidence, text in session.execute(
        stmt.where(t.question_id.in_(ids), t.status == "retired").order_by(t.id)
    ):
        sure[qid], twin[qid] = confidence, text
    counts = select(r_.question_id, func.count()).where(r_.question_id.in_(ids))
    reports = {qid: n for qid, n in session.execute(counts.group_by(r_.question_id))}
    return [
        BankQuestionOut(
            id=r.id,
            theme=r.theme,
            subject=r.subject,
            difficulty=r.difficulty,
            question=r.question,
            choices=list(r.choices),
            correct_index=r.correct_index,
            explanation=clean_explanation(r.explanation),
            hidden=r.status != "active",
            served=r.served,
            reports=reports.get(r.id, 0),
            ai=r.ai,
            human=r.human,
            tags=list(r.tags),
            twin=twin.get(r.id),
            confidence=sure.get(r.id),
        )
        for r in page
    ]


@router.get("/question-pairs", response_model=PairsOut)
def list_pairs(
    _: AdminDep, session: SessionDep, offset: Annotated[int, Query(ge=0)] = 0
) -> PairsOut:
    """Groupes que l'IA n'a pas osé traiter seule, les plus sûres d'abord."""
    every = pairs.groups(session)
    page = every[offset : offset + PAIRS_PAGE]
    shown = {q.id: q for q in _shown(session, pairs.questions_of(session, page))}
    return PairsOut(
        total=len(every),
        groups=[
            GroupOut(
                questions=[shown[i] for i in sorted(g.questions)],
                pairs=[
                    PairOut(
                        id=p.id,
                        confidence=p.confidence,
                        identical=p.identical,
                        double_id=p.question_id,
                        kept_id=p.kept_id,
                    )
                    for p in g.pairs
                ],
            )
            for g in page
        ],
    )


@router.post("/question-pairs", status_code=204)
def settle_pairs(body: PairsIn, _: AdminDep, session: SessionDep) -> Response:
    pairs.settle(session, body.ids, body.decision, body.question_id)
    return Response(status_code=204)


@router.put("/question-pairs/auto", response_model=SubjectTreeOut)
def set_auto(
    body: AutoIn, admin: AdminDep, session: SessionDep, ai: AccountAIDep
) -> SubjectTreeOut:
    """Confiance à partir de laquelle les prochaines recherches agissent sans demander."""
    service.set_doubles_auto(session, body.confidence)
    return _tree(session, admin.id, ai)


@router.post("/question-deletions", status_code=204)
def delete_questions(body: DeleteIn, _: AdminDep, session: SessionDep) -> Response:
    """Supprime pour de bon des questions déjà retirées des parties."""
    done = pairs.delete_questions(session, body.ids)
    log(session, f"Questions supprimées définitivement : {done}")
    session.commit()
    return Response(status_code=204)


@router.get("/questions", response_model=BankPageOut)
def list_questions(
    _: AdminDep,
    session: SessionDep,
    theme: str = "",
    subject: str = "",
    q: Annotated[str, Query(max_length=200)] = "",
    offset: Annotated[int, Query(ge=0)] = 0,
    hidden: bool = False,
) -> BankPageOut:
    """Questions d'un sujet (`subject`), générales d'un thème (`theme`), ou de toute la banque ;
    `q` : cherche dans la question, les choix, l'explication et les tags. `hidden` : les retirées
    des parties au lieu de celles en service."""
    active = TriviaQuestion.status == "active"
    mine, other = (~active, active) if hidden else (active, ~active)
    total, page = search.questions(session, theme, subject, q, offset, PAGE, [mine])
    others, _ignored = search.questions(session, theme, subject, q, 0, 1, [other])
    return BankPageOut(
        total=total,
        active=others if hidden else total,
        hidden=total if hidden else others,
        questions=_shown(session, page),
    )
