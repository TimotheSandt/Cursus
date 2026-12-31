"""Routes des amis (`/api/friends`) et des classements (`/api/leaderboard`)."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.auth.routes import SharerDep, UserDep
from app.db import get_session
from app.friends import service
from app.friends.rules import Board, Period, Scope
from app.friends.schemas import FriendIn, FriendsOut, LeaderboardOut, SiteRankingIn

router = APIRouter(prefix="/api")

SessionDep = Annotated[Session, Depends(get_session)]


def _error(exc: service.FriendError) -> HTTPException:
    return HTTPException(status_code=exc.status, detail=str(exc))


@router.get("/friends", response_model=FriendsOut)
def get_friends(user: UserDep, session: SessionDep) -> FriendsOut:
    return service.overview(session, user)


@router.post("/friends", response_model=FriendsOut)
def ask_friend(body: FriendIn, user: SharerDep, session: SessionDep) -> FriendsOut:
    """Envoie une demande d'ami par pseudo (ou accepte celle déjà reçue)."""
    try:
        service.request(session, user, body.username)
    except service.FriendError as exc:
        raise _error(exc) from exc
    return service.overview(session, user)


@router.post("/friends/{user_id}/accept", response_model=FriendsOut)
def accept_friend(user_id: int, user: UserDep, session: SessionDep) -> FriendsOut:
    try:
        service.answer(session, user, user_id, accept=True)
    except service.FriendError as exc:
        raise _error(exc) from exc
    return service.overview(session, user)


@router.post("/friends/{user_id}/decline", response_model=FriendsOut)
def decline_friend(user_id: int, user: UserDep, session: SessionDep) -> FriendsOut:
    try:
        service.answer(session, user, user_id, accept=False)
    except service.FriendError as exc:
        raise _error(exc) from exc
    return service.overview(session, user)


@router.delete("/friends/{user_id}", response_model=FriendsOut)
def remove_friend(user_id: int, user: UserDep, session: SessionDep) -> FriendsOut:
    """Retire un ami, ou annule une demande envoyée."""
    try:
        service.remove(session, user, user_id)
    except service.FriendError as exc:
        raise _error(exc) from exc
    return service.overview(session, user)


@router.get("/leaderboard", response_model=LeaderboardOut)
def get_leaderboard(
    user: UserDep,
    session: SessionDep,
    board: Board = "global",
    period: Period = "week",
    scope: Scope = "friends",
) -> LeaderboardOut:
    """Classement entre amis ou de tout le site ; `period` est sans effet pour le défi du jour."""
    return service.leaderboard(session, user, board, period, scope)


@router.put("/leaderboard/site", status_code=204)
def join_site_ranking(body: SiteRankingIn, user: UserDep, session: SessionDep) -> None:
    """Apparaître (ou non) dans le classement de tout le site."""
    try:
        service.join_site(session, user, body.joined)
    except service.FriendError as exc:
        raise _error(exc) from exc
