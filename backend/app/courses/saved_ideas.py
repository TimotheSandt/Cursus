"""Idées de cours gardées pour plus tard (CRS-12).

L'élève garde un sujet proposé (page de création, Culture G) ou tapé, sans rien générer.
Les idées gardées sont listées sur la page de création ; créer un cours sur ce sujet la retire.
"""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth.routes import UserDep
from app.db import get_session
from app.models import SavedIdea

router = APIRouter(prefix="/api")
SessionDep = Annotated[Session, Depends(get_session)]

IdeaSource = Literal["creation", "culture", "manuel"]
# Taille des colonnes topic et topic_key.
TOPIC_MAX = 200
# Au-delà, la liste ne sert plus à grand-chose : l'élève fait le tri.
MAX_IDEAS = 200


def topic_key(topic: str) -> str:
    """Sujet normalisé : « Les  Fractales » et « les fractales » sont la même idée."""
    # casefold peut allonger le texte (« ß » → « ss ») : la clé reste à la taille de la colonne.
    return " ".join(topic.split()).casefold()[:TOPIC_MAX]


class SavedIdeaIn(BaseModel):
    topic: str = Field(min_length=2, max_length=TOPIC_MAX)
    reason: str = Field(default="", max_length=300)
    source: IdeaSource = "manuel"

    @field_validator("topic", "reason")
    @classmethod
    def _clean(cls, value: str) -> str:
        return " ".join(value.split())

    @field_validator("topic")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if len(value) < 2:
            raise ValueError("sujet trop court")
        return value


class SavedIdeaOut(BaseModel):
    id: int
    topic: str
    reason: str
    source: IdeaSource


def _out(idea: SavedIdea) -> SavedIdeaOut:
    return SavedIdeaOut(
        id=idea.id,
        topic=idea.topic,
        reason=idea.reason,
        source=idea.source,
    )


def ideas_of(session: Session, user_id: int) -> list[SavedIdea]:
    return list(
        session.scalars(
            select(SavedIdea)
            .where(SavedIdea.user_id == user_id)
            .order_by(SavedIdea.created_at.desc(), SavedIdea.id.desc())
        )
    )


def forget_topic(session: Session, user_id: int, topic: str) -> None:
    """Retire l'idée gardée sur ce sujet (le cours vient d'être créé). Sans commit."""
    found = session.scalar(
        select(SavedIdea).where(
            SavedIdea.user_id == user_id, SavedIdea.topic_key == topic_key(topic)
        )
    )
    if found is not None:
        session.delete(found)


@router.get("/ideas", response_model=list[SavedIdeaOut])
def list_saved_ideas(user: UserDep, session: SessionDep) -> list[SavedIdeaOut]:
    """Idées gardées pour plus tard, les plus récentes d'abord."""
    return [_out(i) for i in ideas_of(session, user.id)]


@router.post("/ideas", response_model=SavedIdeaOut)
def save_idea(body: SavedIdeaIn, user: UserDep, session: SessionDep) -> SavedIdeaOut:
    """Garde une idée. Déjà gardée : renvoie celle-ci, sans doublon."""
    key = topic_key(body.topic)
    found = session.scalar(
        select(SavedIdea).where(SavedIdea.user_id == user.id, SavedIdea.topic_key == key)
    )
    if found is not None:
        return _out(found)
    if len(ideas_of(session, user.id)) >= MAX_IDEAS:
        raise HTTPException(
            status_code=409,
            detail=f"Déjà {MAX_IDEAS} idées gardées : retire celles qui ne t'intéressent plus.",
        )
    idea = SavedIdea(
        user_id=user.id, topic=body.topic, topic_key=key, reason=body.reason, source=body.source
    )
    session.add(idea)
    try:
        session.commit()
    except IntegrityError:
        # Même idée gardée au même moment (double clic, deux onglets) : renvoyer celle-ci.
        session.rollback()
        existing = session.scalar(
            select(SavedIdea).where(SavedIdea.user_id == user.id, SavedIdea.topic_key == key)
        )
        if existing is None:
            raise
        return _out(existing)
    return _out(idea)


@router.delete("/ideas/{idea_id}", status_code=204)
def delete_idea(idea_id: int, user: UserDep, session: SessionDep) -> Response:
    idea = session.get(SavedIdea, idea_id)
    if idea is None or idea.user_id != user.id:
        raise HTTPException(status_code=404, detail="Idée introuvable")
    session.delete(idea)
    session.commit()
    return Response(status_code=204)
