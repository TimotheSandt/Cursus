"""Chercher dans les questions de la banque, pour l'administrateur et les rédacteurs."""

from collections.abc import Collection

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.orm import Session

from app.culture import rules, subjects
from app.models import TriviaQuestion


def questions(
    session: Session,
    theme: str,
    subject: str,
    query: str,
    offset: int,
    limit: int,
    where: Collection[ColumnElement[bool]] = (),
) -> tuple[int, list[TriviaQuestion]]:
    """Combien de questions trouvées, et une page (les plus récentes d'abord). Celles d'un sujet
    (`subject`), générales d'un thème (`theme`), ou de toute la banque ; `query` : cherche dans
    la question, les choix, l'explication et les tags."""
    stmt = (
        select(TriviaQuestion)
        .where(TriviaQuestion.deleted.is_(False), *where)
        .order_by(TriviaQuestion.id.desc())
    )
    if subject:
        stmt = stmt.where(subjects.on_subject(session, subject))
    elif theme:
        stmt = stmt.where(TriviaQuestion.theme == theme, TriviaQuestion.subject_key == "")
    if words := rules.normalize(query).split():
        # Sans accents ni majuscules : comparé ici, pas en base (colonnes utiles seulement).
        texts = session.execute(
            stmt.with_only_columns(
                TriviaQuestion.id,
                TriviaQuestion.question,
                TriviaQuestion.subject,
                TriviaQuestion.explanation,
                TriviaQuestion.choices,
                TriviaQuestion.tags,
            )
        )
        found = []
        for qid, question, about, explanation, choices, tags in texts:
            text = rules.normalize(" ".join([question, about, explanation, *choices, *tags]))
            if all(w in text for w in words):
                found.append(qid)
        total = len(found)
        stmt = stmt.where(TriviaQuestion.id.in_(found[offset : offset + limit]))
    else:
        count = stmt.with_only_columns(func.count(), maintain_column_froms=True).order_by(None)
        total = session.scalar(count) or 0
        stmt = stmt.offset(offset).limit(limit)
    return total, list(session.scalars(stmt))
