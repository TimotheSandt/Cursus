"""Partage d'une connexion d'IA avec un ami (`/api/settings/shares`), voir sharing.py."""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.ai import sharing
from app.ai.model_rule import Mode, ModelRule
from app.ai.registry import get_kind
from app.auth.routes import SharerDep, UserDep
from app.db import get_session
from app.models import AIConnection, AIShare, User

router = APIRouter(prefix="/api/settings/shares")

SessionDep = Annotated[Session, Depends(get_session)]
# Dollars par mois.
Limit = Annotated[float, Field(ge=0.1, le=1000, allow_inf_nan=False)]

Models = Annotated[
    list[Annotated[str, Field(min_length=1, max_length=200, pattern=r"^\S+$")]],
    Field(max_length=50),
]


class ShareOut(BaseModel):
    id: int
    connection_id: int
    # L'autre compte : l'invité (partage fait) ou le propriétaire (partage reçu).
    username: str
    # Nom de la connexion (partage fait) ou du fournisseur (partage reçu).
    connection: str
    limit_usd: float
    # Dépensé depuis le 1er du mois.
    spent_usd: float
    accepted: bool
    paused: bool
    models_mode: Mode
    models: list[str]
    created_at: datetime


class SharesOut(BaseModel):
    given: list[ShareOut]
    received: list[ShareOut]


class ShareIn(BaseModel):
    connection_id: int
    username: str = Field(min_length=1, max_length=100)
    limit_usd: Limit
    models_mode: Mode = "all"
    models: Models = []


class ShareChange(BaseModel):
    limit_usd: Limit
    paused: bool = False
    # Absent : modèles permis inchangés.
    models_mode: Mode | None = None
    models: Models = []


def _share(
    session: Session, share: AIShare, conn: AIConnection, other: User, owner_id: int
) -> ShareOut:
    kind = get_kind(conn.kind, is_admin=False)
    provider = kind.label if kind else conn.kind
    rule = sharing.rule_of(share)
    return ShareOut(
        id=share.id,
        connection_id=conn.id,
        username=other.username or "?",
        # Le nom donné par le propriétaire reste chez lui.
        connection=(conn.label or provider) if other.id != owner_id else provider,
        limit_usd=share.limit_usd,
        spent_usd=sharing.spent(session, owner_id, share),
        accepted=share.accepted_at is not None,
        paused=share.paused,
        models_mode=rule.mode,
        models=list(rule.names),
        created_at=share.created_at,
    )


def _out(session: Session, user: User) -> SharesOut:
    return SharesOut(
        given=[_share(session, *row, owner_id=user.id) for row in sharing.given(session, user.id)],
        received=[
            _share(session, share, conn, owner, owner_id=owner.id)
            for share, conn, owner in sharing.received(session, user.id)
        ],
    )


def _error(exc: sharing.ShareError) -> HTTPException:
    return HTTPException(status_code=exc.status, detail=str(exc))


@router.get("", response_model=SharesOut)
def read_shares(user: UserDep, session: SessionDep) -> SharesOut:
    return _out(session, user)


@router.post("", response_model=SharesOut, status_code=201)
def create_share(body: ShareIn, user: SharerDep, session: SessionDep) -> SharesOut:
    """Invite un compte, par son pseudo, à utiliser une connexion."""
    try:
        sharing.create(
            session,
            user,
            body.connection_id,
            body.username,
            body.limit_usd,
            ModelRule(body.models_mode, tuple(body.models)),
        )
    except sharing.ShareError as exc:
        raise _error(exc) from exc
    return _out(session, user)


@router.put("/{share_id}", response_model=SharesOut)
def change_share(share_id: int, body: ShareChange, user: UserDep, session: SessionDep) -> SharesOut:
    """Change la limite et les modèles permis, met en pause ou reprend (propriétaire)."""
    rule = ModelRule(body.models_mode, tuple(body.models)) if body.models_mode else None
    try:
        sharing.change(session, user, share_id, body.limit_usd, body.paused, rule)
    except sharing.ShareError as exc:
        raise _error(exc) from exc
    return _out(session, user)


@router.post("/{share_id}/accept", response_model=SharesOut)
def accept_share(share_id: int, user: UserDep, session: SessionDep) -> SharesOut:
    try:
        sharing.accept(session, user, share_id)
    except sharing.ShareError as exc:
        raise _error(exc) from exc
    return _out(session, user)


@router.delete("/{share_id}", response_model=SharesOut)
def stop_share(share_id: int, user: UserDep, session: SessionDep) -> SharesOut:
    """Arrête le partage : propriétaire, ou invité (refuser, ne plus l'utiliser)."""
    try:
        sharing.stop(session, user, share_id)
    except sharing.ShareError as exc:
        raise _error(exc) from exc
    return _out(session, user)
