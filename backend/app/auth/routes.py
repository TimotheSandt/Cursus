"""Inscription, connexion, déconnexion et compte courant."""

import time
from collections import defaultdict, deque
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.auth import service
from app.config import Settings, get_settings
from app.db import get_session
from app.models import User

router = APIRouter(prefix="/api/auth")

SessionDep = Annotated[Session, Depends(get_session)]
SettingsDep = Annotated[Settings, Depends(get_settings)]

COOKIE = "cursus_session"


def request_token(request: Request) -> str | None:
    """Jeton de session : cookie (site web), sinon en-tête `Authorization: Bearer` (app mobile).

    Le jeton de l'en-tête n'est jamais envoyé seul par un navigateur : pas de risque de requête
    forgée depuis un autre site.
    """
    token = request.cookies.get(COOKIE)
    if token:
        return token
    scheme, _, value = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() != "bearer":
        return None
    return value.strip() or None


def current_user(request: Request, session: SessionDep) -> User:
    """Compte de la requête (cookie de session ou jeton de l'app mobile), sinon 401."""
    token = request_token(request)
    user = service.user_for_token(session, token) if token else None
    if user is None:
        raise HTTPException(status_code=401, detail="Connexion requise")
    return user


UserDep = Annotated[User, Depends(current_user)]


class Credentials(BaseModel):
    email: str = Field(min_length=3, max_length=320, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: str = Field(min_length=10, max_length=200)


class LoginIn(BaseModel):
    email: str = Field(max_length=320)
    password: str = Field(max_length=200)


class UserOut(BaseModel):
    id: int
    email: str
    is_admin: bool


class TokenOut(BaseModel):
    """Connexion de l'app mobile : le jeton est gardé par l'app et renvoyé dans `Authorization`."""

    token: str
    user: UserOut


class _Attempts:
    """Échecs de connexion récents par adresse IP (en mémoire, un seul processus)."""

    def __init__(self, limit: int = 10, window: float = 15 * 60) -> None:
        self.limit = limit
        self.window = window
        self._failures: defaultdict[str, deque[float]] = defaultdict(deque)

    def _recent(self, key: str) -> deque[float]:
        failures = self._failures[key]
        while failures and failures[0] < time.monotonic() - self.window:
            failures.popleft()
        if not failures:
            del self._failures[key]
        return failures

    def blocked(self, key: str) -> bool:
        return len(self._recent(key)) >= self.limit

    def fail(self, key: str) -> None:
        self._failures[key].append(time.monotonic())

    def reset(self, key: str) -> None:
        self._failures.pop(key, None)


login_attempts = _Attempts()


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "inconnu"


def _set_cookie(response: Response, settings: Settings, token: str) -> None:
    response.set_cookie(
        COOKIE,
        token,
        max_age=settings.session_days * 24 * 3600,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
    )


def _out(user: User) -> UserOut:
    return UserOut(id=user.id, email=user.email, is_admin=user.is_admin)


@router.post("/register", response_model=UserOut, status_code=201)
def register(
    body: Credentials, response: Response, session: SessionDep, settings: SettingsDep
) -> UserOut:
    if not settings.allow_registration:
        raise HTTPException(status_code=403, detail="Les inscriptions sont fermées")
    try:
        user = service.register(session, settings, body.email, body.password)
    except service.EmailTaken as exc:
        raise HTTPException(
            status_code=409, detail="Un compte existe déjà avec cet e-mail"
        ) from exc
    _set_cookie(response, settings, service.open_session(session, settings, user))
    return _out(user)


def _authenticate(body: LoginIn, request: Request, session: Session) -> User:
    """Compte des identifiants, avec la limite d'essais par adresse IP (429), sinon 401."""
    ip = _client_ip(request)
    if login_attempts.blocked(ip):
        raise HTTPException(status_code=429, detail="Trop d'essais : réessaie dans 15 minutes")
    user = service.authenticate(session, body.email, body.password)
    if user is None:
        login_attempts.fail(ip)
        raise HTTPException(status_code=401, detail="E-mail ou mot de passe incorrect")
    login_attempts.reset(ip)
    return user


@router.post("/login", response_model=UserOut)
def login(
    body: LoginIn,
    request: Request,
    response: Response,
    session: SessionDep,
    settings: SettingsDep,
) -> UserOut:
    user = _authenticate(body, request, session)
    _set_cookie(response, settings, service.open_session(session, settings, user))
    return _out(user)


@router.post("/token", response_model=TokenOut)
def mobile_token(
    body: LoginIn, request: Request, session: SessionDep, settings: SettingsDep
) -> TokenOut:
    """Connexion de l'app mobile (MOB-02) : même session qu'au web, jeton dans la réponse."""
    user = _authenticate(body, request, session)
    return TokenOut(token=service.open_session(session, settings, user), user=_out(user))


@router.post("/logout", status_code=204)
def logout(request: Request, session: SessionDep) -> Response:
    token = request_token(request)
    if token:
        service.close_session(session, token)
    response = Response(status_code=204)
    response.delete_cookie(COOKIE, path="/")
    return response


@router.get("/me", response_model=UserOut)
def me(user: UserDep) -> UserOut:
    return _out(user)
