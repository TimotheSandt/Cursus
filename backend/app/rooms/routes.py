"""Routes des salons de quiz (`/api/rooms`) et recherche de joueurs (`/api/players`)."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.ai.routes import FactoryDep, SettingsDep
from app.auth.routes import SharerDep, UserDep
from app.auth.service import search_username
from app.culture.routes import CultureAIDep
from app.db import get_session
from app.models import QuizRoom, User
from app.rooms import service
from app.rooms.schemas import (
    AnswerIn,
    ContributeIn,
    InviteIn,
    NextIn,
    RoomIn,
    RoomOut,
    RoomsOverview,
)
from app.rooms.writing import AIAccess

router = APIRouter(prefix="/api")

SessionDep = Annotated[Session, Depends(get_session)]


def _access(settings: SettingsDep, factory: FactoryDep) -> AIAccess:
    return AIAccess(settings, factory)


AccessDep = Annotated[AIAccess, Depends(_access)]


def _error(exc: service.RoomError) -> HTTPException:
    return HTTPException(status_code=exc.status, detail=str(exc))


def _state(session: Session, room: QuizRoom, user: User) -> RoomOut:
    service.touch(session, room, user.id)
    service.sync(session, room)
    return service.state(session, room, user)


@router.get("/players", response_model=list[str])
def search_players(
    q: Annotated[str, Query(max_length=100)], user: UserDep, session: SessionDep
) -> list[str]:
    """Pseudos qui commencent par `q` (jamais d'e-mail)."""
    return [u.username for u in search_username(session, q, user.id) if u.username]


@router.get("/rooms", response_model=RoomsOverview)
def get_overview(user: UserDep, session: SessionDep) -> RoomsOverview:
    return service.overview(session, user)


@router.post("/rooms", response_model=RoomOut, status_code=201)
def create_room(body: RoomIn, user: SharerDep, session: SessionDep, access: AccessDep) -> RoomOut:
    try:
        return _state(session, service.create(session, user, body, access), user)
    except service.RoomError as exc:
        raise _error(exc) from exc


@router.get("/rooms/{code}", response_model=RoomOut)
def get_room(code: str, user: UserDep, session: SessionDep) -> RoomOut:
    """État du salon, relu chaque seconde par les joueurs ; fait aussi avancer la partie."""
    try:
        return _state(session, service.member_room(session, user, code), user)
    except service.RoomError as exc:
        raise _error(exc) from exc


@router.put("/rooms/{code}", response_model=RoomOut)
def configure_room(
    code: str, body: RoomIn, user: UserDep, session: SessionDep, access: AccessDep
) -> RoomOut:
    try:
        return _state(session, service.configure(session, user, code, body, access), user)
    except service.RoomError as exc:
        raise _error(exc) from exc


@router.post("/rooms/{code}/join", response_model=RoomOut)
def join_room(code: str, user: UserDep, session: SessionDep) -> RoomOut:
    try:
        return _state(session, service.join(session, user, code), user)
    except service.RoomError as exc:
        raise _error(exc) from exc


@router.post("/rooms/{code}/leave", status_code=204)
def leave_room(code: str, user: UserDep, session: SessionDep) -> None:
    try:
        service.leave(session, user, code)
    except service.RoomError as exc:
        raise _error(exc) from exc


@router.post("/rooms/{code}/invites", status_code=204)
def invite(code: str, body: InviteIn, user: SharerDep, session: SessionDep) -> None:
    try:
        service.invite(session, user, code, body.username)
    except service.RoomError as exc:
        raise _error(exc) from exc


@router.post("/rooms/{code}/decline", status_code=204)
def decline(code: str, user: UserDep, session: SessionDep) -> None:
    try:
        service.decline(session, user, code)
    except service.RoomError as exc:
        raise _error(exc) from exc


@router.post("/rooms/{code}/start", response_model=RoomOut)
async def start_game(
    code: str,
    user: UserDep,
    session: SessionDep,
    factory: FactoryDep,
    ai: CultureAIDep,
    access: AccessDep,
) -> RoomOut:
    """Lance une partie (hôte) : les questions se préparent en arrière-plan."""
    try:
        room = service.launch(session, factory, user, code, ai.writer, ai.reviewer, access)
        return _state(session, room, user)
    except service.RoomError as exc:
        raise _error(exc) from exc


@router.put("/rooms/{code}/ai", response_model=RoomOut)
def contribute(
    code: str, body: ContributeIn, user: UserDep, session: SessionDep, access: AccessDep
) -> RoomOut:
    """« Mon IA participe » : donne, change ou retire son accord (salon participatif)."""
    try:
        room = service.contribute(session, user, code, body.on, body.limit_usd, access)
        return _state(session, room, user)
    except service.RoomError as exc:
        raise _error(exc) from exc


@router.post("/rooms/{code}/write", response_model=RoomOut)
async def write_share(
    code: str, user: UserDep, session: SessionDep, factory: FactoryDep, access: AccessDep
) -> RoomOut:
    """Fait écrire un lot de questions par sa propre IA, avant la partie."""
    try:
        return _state(session, service.write_share(session, factory, user, code, access), user)
    except service.RoomError as exc:
        raise _error(exc) from exc


@router.post("/rooms/{code}/begin", response_model=RoomOut)
def begin_game(code: str, user: UserDep, session: SessionDep) -> RoomOut:
    """Commence la partie (hôte), une fois les questions prêtes."""
    try:
        return _state(session, service.begin(session, user, code), user)
    except service.RoomError as exc:
        raise _error(exc) from exc


@router.post("/rooms/{code}/host", response_model=RoomOut)
def take_over(code: str, user: UserDep, session: SessionDep) -> RoomOut:
    """Prend la place de l'hôte absent."""
    try:
        return _state(session, service.take_over(session, user, code), user)
    except service.RoomError as exc:
        raise _error(exc) from exc


@router.post("/rooms/{code}/answers", response_model=RoomOut)
def answer(code: str, body: AnswerIn, user: UserDep, session: SessionDep) -> RoomOut:
    try:
        room = service.answer(
            session, user, code, body.question_id, body.choice, body.validate_choice
        )
        return _state(session, room, user)
    except service.RoomError as exc:
        raise _error(exc) from exc


@router.post("/rooms/{code}/next", response_model=RoomOut)
def next_question(code: str, body: NextIn, user: UserDep, session: SessionDep) -> RoomOut:
    try:
        room = service.skip_reveal(session, user, code, body.number)
        return _state(session, room, user)
    except service.RoomError as exc:
        raise _error(exc) from exc
