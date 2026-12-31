"""Ce que l'administrateur décide des doubles (CUL-31) : paires dont l'IA n'était pas assez sûre,
et suppression définitive des questions retirées."""

from collections.abc import Sequence
from typing import Literal

from sqlalchemy import Select, String, cast, delete, func, or_, select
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

# accept : ce que l'IA propose ; retire_double, retire_kept : retirer l'une ou l'autre ; link :
# garder les deux, jamais dans la même partie ; apart : garder les deux, sans lien.
Decision = Literal["accept", "retire_double", "retire_kept", "link", "apart"]


def _waiting() -> Select[TriviaTwin]:
    """Paires à décider ; pas celles dont une question a quitté les parties depuis."""
    double, kept = aliased(TriviaQuestion), aliased(TriviaQuestion)
    return (
        select(TriviaTwin)
        .join(double, double.id == TriviaTwin.question_id)
        .join(kept, kept.id == TriviaTwin.kept_id)
        .where(TriviaTwin.status == "waiting", double.status == "active", kept.status == "active")
    )


def count(session: Session) -> int:
    return session.scalar(select(func.count()).select_from(_waiting().subquery())) or 0


def waiting(session: Session, offset: int, limit: int) -> Sequence[TriviaTwin]:
    stmt = _waiting().order_by(TriviaTwin.confidence.desc(), TriviaTwin.id)
    return session.scalars(stmt.offset(offset).limit(limit)).all()


def questions_of(session: Session, found: Sequence[TriviaTwin]) -> Sequence[TriviaQuestion]:
    ids = {i for p in found for i in (p.question_id, p.kept_id)}
    return session.scalars(select(TriviaQuestion).where(TriviaQuestion.id.in_(ids))).all()


def settle(session: Session, ids: Sequence[int] | None, decision: Decision) -> None:
    """Applique une décision à ces paires (None : à toutes). Déjà décidées : ignorées."""
    stmt = _waiting().order_by(TriviaTwin.confidence.desc(), TriviaTwin.id)
    if ids is not None:
        stmt = stmt.where(TriviaTwin.id.in_(ids))
    for pair in session.scalars(stmt).all():
        double = session.get_one(TriviaQuestion, pair.question_id)
        kept = session.get_one(TriviaQuestion, pair.kept_id)
        if double.status != "active" or kept.status != "active":
            continue  # retirée à l'instant par une autre paire
        if decision == "apart":
            pair.status = "apart"
            continue
        twins.join(session, double, kept)
        if decision == "link" or (decision == "accept" and not pair.identical):
            pair.status = "linked"
            continue
        if decision == "retire_kept":
            pair.question_id, pair.kept_id = pair.kept_id, pair.question_id
            double = kept
        double.status, pair.status = twins.SET_ASIDE, "retired"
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
