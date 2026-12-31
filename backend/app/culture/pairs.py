"""Ce que l'administrateur décide des doubles (CUL-31) : paires dont l'IA n'était pas assez sûre,
et suppression définitive des questions retirées."""

from collections.abc import Sequence
from dataclasses import dataclass
from itertools import combinations
from typing import Literal

from sqlalchemy import Select, String, cast, delete, or_, select
from sqlalchemy.orm import Session, aliased

from app.culture import twins
from app.models import (
    QuizRoom,
    TriviaAnswer,
    TriviaDaily,
    TriviaQuestion,
    TriviaQuestionSubject,
    TriviaQuiz,
    TriviaRating,
    TriviaReport,
    TriviaReview,
    TriviaTwin,
)

# accept : ce que l'IA propose ; retire : retirer une question ; link : garder les questions, jamais
# dans la même partie ; apart : garder les questions, sans lien.
Decision = Literal["accept", "retire", "link", "apart"]

# Questions montrées ensemble au plus.
MAX_GROUP = 6


@dataclass(eq=False)
class Group:
    """Questions reliées par des paires à décider : A et B, B et C, A et C."""

    questions: set[int]
    pairs: list[TriviaTwin]


def _waiting() -> Select[TriviaTwin]:
    """Paires à décider ; pas celles dont une question a quitté les parties depuis."""
    double, kept = aliased(TriviaQuestion), aliased(TriviaQuestion)
    return (
        select(TriviaTwin)
        .join(double, double.id == TriviaTwin.question_id)
        .join(kept, kept.id == TriviaTwin.kept_id)
        .where(TriviaTwin.status == "waiting", double.status == "active", kept.status == "active")
    )


def groups(session: Session) -> list[Group]:
    """Les paires à décider, par groupes de questions, les plus sûres d'abord. Un groupe trop
    grand n'aiderait pas à décider : la paire de trop en ouvre un autre."""
    found: list[Group] = []
    of: dict[int, Group] = {}
    stmt = _waiting().order_by(TriviaTwin.confidence.desc(), TriviaTwin.id)
    for pair in session.scalars(stmt).all():
        ends = {pair.question_id, pair.kept_id}
        near = list(dict.fromkeys(of[i] for i in ends if i in of))
        together = ends.union(*(g.questions for g in near))
        if len(together) > MAX_GROUP:
            found.append(Group(ends, [pair]))
            for i in ends:
                of.setdefault(i, found[-1])
            continue
        if near:
            group = near[0]
            for other in near[1:]:
                group.pairs += other.pairs
                found.remove(other)
        else:
            group = Group(set(), [])
            found.append(group)
        group.questions = together
        group.pairs.append(pair)
        for i in together:
            of[i] = group
    return found


def questions_of(session: Session, shown: Sequence[Group]) -> Sequence[TriviaQuestion]:
    ids = {i for g in shown for i in g.questions}
    return session.scalars(select(TriviaQuestion).where(TriviaQuestion.id.in_(ids))).all()


def drop_unlikely(session: Session) -> int:
    """Écarte sans IA les paires en attente que `twins.likely` refuse désormais (celles d'avant
    cette règle). Renvoie leur nombre."""
    dropped = 0
    for pair in session.scalars(_waiting()).all():
        double = session.get_one(TriviaQuestion, pair.question_id)
        kept = session.get_one(TriviaQuestion, pair.kept_id)
        if not twins.likely(double, kept, pair.confidence):
            pair.status = "apart"
            dropped += 1
    session.commit()
    return dropped


def pass_on(session: Session, gone: int) -> int:
    """La question `gone` part : ses paires n'ont plus lieu d'être, mais celles qui lui
    ressemblaient se ressemblent peut-être. Chaque paire jamais jugée entre elles est à décider.
    Renvoie leur nombre."""
    added = 0
    t, q = TriviaTwin, TriviaQuestion
    near: dict[int, TriviaTwin] = {}
    for pair in session.scalars(select(t).where(or_(t.question_id == gone, t.kept_id == gone))):
        if pair.status in ("waiting", "retired"):
            near[pair.kept_id if pair.question_id == gone else pair.question_id] = pair
    active = select(q).where(q.id.in_(near), q.status == "active")
    rows = session.scalars(active.order_by(q.served.desc(), q.id)).all()
    both = select(t.question_id, t.kept_id).where(t.question_id.in_(near), t.kept_id.in_(near))
    known = {frozenset((a, b)) for a, b in session.execute(both)}
    for kept, double in combinations(rows, 2):
        one, two = near[kept.id], near[double.id]
        sure = min(one.confidence, two.confidence)
        if frozenset((kept.id, double.id)) in known or (kept.fact and kept.fact == double.fact):
            continue
        if not twins.likely(kept, double, sure):
            continue
        added += 1
        session.add(
            TriviaTwin(
                question_id=double.id,
                kept_id=kept.id,
                identical=one.identical and two.identical,
                confidence=sure,
                status="waiting",
            )
        )
    session.flush()
    return added


def _retire(session: Session, pair: TriviaTwin, gone: int) -> None:
    if pair.question_id != gone:
        pair.question_id, pair.kept_id = pair.kept_id, pair.question_id
    double = session.get_one(TriviaQuestion, pair.question_id)
    twins.join(session, double, session.get_one(TriviaQuestion, pair.kept_id))
    double.status, pair.status = twins.SET_ASIDE, "retired"
    session.flush()
    pass_on(session, gone)


def settle(
    session: Session, ids: Sequence[int] | None, decision: Decision, question: int | None = None
) -> None:
    """Applique une décision à ces paires (None : à toutes). `question` : seulement à celles de
    cette question, et c'est elle qui est retirée. Déjà décidées : ignorées."""
    stmt = _waiting().order_by(TriviaTwin.confidence.desc(), TriviaTwin.id)
    if ids is not None:
        stmt = stmt.where(TriviaTwin.id.in_(ids))
    if question is not None:
        stmt = stmt.where(or_(TriviaTwin.question_id == question, TriviaTwin.kept_id == question))
    # Une question retirée peut laisser d'autres paires à décider : « tout » les comprend.
    while found := session.scalars(stmt).all():
        for pair in found:
            double = session.get_one(TriviaQuestion, pair.question_id)
            kept = session.get_one(TriviaQuestion, pair.kept_id)
            if double.status != "active" or kept.status != "active":
                continue  # retirée à l'instant par une autre paire
            if decision == "retire" or (decision == "accept" and pair.identical):
                _retire(session, pair, question or pair.question_id)
            elif decision == "apart":
                pair.status = "apart"
            else:
                twins.join(session, double, kept)
                pair.status = "linked"
        session.flush()
    session.commit()


def delete_questions(session: Session, ids: Sequence[int]) -> int:
    """Supprime des questions retirées. Jamais jouée, une question est effacée ; déjà jouée, elle
    n'est plus montrée ni remise en jeu, mais reste lisible dans les anciennes parties."""
    q = TriviaQuestion
    stmt = select(q).where(q.id.in_(ids), q.status != "active", q.deleted.is_(False))
    found = session.scalars(stmt).all()
    wanted = {r.id for r in found}
    if not wanted:
        return 0
    used = {r.id for r in found if r.served}
    unknown = wanted - used
    lists = (TriviaQuiz.question_ids, TriviaDaily.question_ids, QuizRoom.question_ids)
    for listed in lists if unknown else ():
        # Premier tri en base (« 12 » trouve aussi « 112 »), puis comparaison exacte ici.
        near = or_(*(cast(listed, String).contains(str(i)) for i in unknown))
        for played in session.scalars(select(listed).where(near)):
            used.update(unknown.intersection(played))
    for asked in (
        TriviaAnswer.question_id,
        TriviaReview.question_id,
        TriviaRating.question_id,
    ):
        used.update(session.scalars(select(asked).where(asked.in_(wanted))))
    session.execute(delete(TriviaReport).where(TriviaReport.question_id.in_(wanted)))
    session.execute(
        delete(TriviaTwin).where(
            or_(TriviaTwin.question_id.in_(wanted), TriviaTwin.kept_id.in_(wanted))
        )
    )
    unused = wanted - used
    subject = TriviaQuestionSubject
    session.execute(delete(subject).where(subject.question_id.in_(unused)))
    for row in found:
        if row.id in unused:
            session.delete(row)
        else:
            row.deleted = True
    return len(wanted)
