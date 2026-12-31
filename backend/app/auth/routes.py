"""Inscription, connexion, déconnexion et compte courant."""

import time
from collections import defaultdict, deque
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.auth import external, passwords, service
from app.auth.security import verify_password
from app.config import Settings, get_settings
from app.db import get_session
from app.models import User

router = APIRouter(prefix="/api/auth")

SessionDep = Annotated[Session, Depends(get_session)]
SettingsDep = Annotated[Settings, Depends(get_settings)]

COOKIE = "cursus_session"


def current_user(request: Request, session: SessionDep) -> User:
    """Compte de la requête (cookie de session), sinon 401."""
    token = request.cookies.get(COOKIE)
    user = service.user_for_token(session, token) if token else None
    if user is None:
        raise HTTPException(status_code=401, detail="Connexion requise")
    service.touch(session, user)
    return user


UserDep = Annotated[User, Depends(current_user)]


def _admin(user: UserDep) -> User:
    if not user.is_admin:
        raise HTTPException(status_code=403, detail="Réservé à l'administrateur.")
    return user


AdminDep = Annotated[User, Depends(_admin)]


def _sharer(user: UserDep) -> User:
    if user.sharing_blocked:
        raise HTTPException(status_code=403, detail=service.SHARING_BLOCKED)
    return user


def is_quiz_editor(user: User) -> bool:
    """L'administrateur, ou un compte à qui il a donné le rôle (ADM-10) et dont le partage n'est
    pas bloqué : ces questions vont à tout le monde."""
    return user.is_admin or (user.quiz_editor and not user.sharing_blocked)


def _editor(user: UserDep) -> User:
    if not is_quiz_editor(user):
        raise HTTPException(status_code=403, detail="Réservé aux rédacteurs de quiz.")
    return user


# Compte qui a le droit de partager : à prendre dans toute route qui publie, partage ou invite.
SharerDep = Annotated[User, Depends(_sharer)]

EditorDep = Annotated[User, Depends(_editor)]


class RegisterIn(BaseModel):
    email: str = Field(min_length=3, max_length=320, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    # Les règles (longueur, facile à deviner) sont dans auth/passwords.py : elles dépendent d'un
    # réglage du site.
    password: str = Field(max_length=passwords.MAX_LENGTH)
    username: str = Field(max_length=100)


class LoginIn(BaseModel):
    email: str = Field(max_length=320)
    password: str = Field(max_length=200)


class UsernameIn(BaseModel):
    username: str = Field(max_length=100)


class ResetIn(BaseModel):
    token: str = Field(min_length=1, max_length=200)
    password: str = Field(max_length=passwords.MAX_LENGTH)


class PasswordIn(BaseModel):
    # Ignoré pour un compte qui n'a pas encore de mot de passe.
    current_password: str = Field(default="", max_length=passwords.MAX_LENGTH)
    password: str = Field(max_length=passwords.MAX_LENGTH)


class ProviderOut(BaseModel):
    kind: external.Kind
    label: str


class OptionsOut(BaseModel):
    """Ce que la page de connexion doit savoir avant qu'on ait un compte."""

    password_min_length: int
    weak_passwords_allowed: bool
    # Services de connexion configurés (external.py) : les autres ne sont pas proposés.
    providers: list[ProviderOut]


class UserOut(BaseModel):
    id: int
    email: str
    # Pseudo montré aux autres comptes ; None : l'app le demande avant tout.
    username: str | None
    is_admin: bool
    sharing_blocked: bool
    # Peut préparer le défi du lendemain et écrire des questions (ADM-10).
    quiz_editor: bool
    # Faux : compte créé avec un service (Google…), sans mot de passe pour l'instant.
    has_password: bool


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
_TOO_MANY = "Trop d'essais : réessaie dans 15 minutes"


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "inconnu"


def set_session_cookie(response: Response, settings: Settings, token: str) -> None:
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
    return UserOut(
        id=user.id,
        email=user.email,
        username=user.username,
        is_admin=user.is_admin,
        sharing_blocked=user.sharing_blocked,
        quiz_editor=is_quiz_editor(user),
        has_password=user.password_hash is not None,
    )


def _username_error(exc: Exception) -> HTTPException:
    if isinstance(exc, service.UsernameTaken):
        return HTTPException(status_code=409, detail="Ce pseudo est déjà pris")
    return HTTPException(status_code=422, detail=str(exc))


@router.get("/options", response_model=OptionsOut)
def options(session: SessionDep, settings: SettingsDep) -> OptionsOut:
    weak = service.weak_passwords_allowed(session)
    return OptionsOut(
        password_min_length=passwords.min_length(weak),
        weak_passwords_allowed=weak,
        providers=[
            ProviderOut(kind=kind, label=external.SERVICES[kind].label)
            for kind in external.available(session, settings)
        ],
    )


@router.post("/register", response_model=UserOut, status_code=201)
def register(
    body: RegisterIn, response: Response, session: SessionDep, settings: SettingsDep
) -> UserOut:
    if not service.registration_open(session, settings):
        raise HTTPException(status_code=403, detail="Les inscriptions sont fermées")
    try:
        service.check_password(session, body.password, body.email, body.username)
        user = service.register(session, settings, body.email, body.password, body.username)
    except service.EmailTaken as exc:
        raise HTTPException(
            status_code=409, detail="Un compte existe déjà avec cet e-mail"
        ) from exc
    except (service.BadUsername, service.UsernameTaken) as exc:
        raise _username_error(exc) from exc
    except passwords.WeakPassword as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    set_session_cookie(response, settings, service.open_session(session, settings, user))
    return _out(user)


@router.post("/login", response_model=UserOut)
def login(
    body: LoginIn,
    request: Request,
    response: Response,
    session: SessionDep,
    settings: SettingsDep,
) -> UserOut:
    ip = _client_ip(request)
    if login_attempts.blocked(ip):
        raise HTTPException(status_code=429, detail=_TOO_MANY)
    user = service.authenticate(session, body.email, body.password)
    if user is None:
        login_attempts.fail(ip)
        raise HTTPException(status_code=401, detail="E-mail ou mot de passe incorrect")
    login_attempts.reset(ip)
    if user.suspended:
        raise HTTPException(
            status_code=403, detail="Ce compte est suspendu : contacte l'administrateur du site."
        )
    set_session_cookie(response, settings, service.open_session(session, settings, user))
    return _out(user)


@router.post("/logout", status_code=204)
def logout(request: Request, session: SessionDep) -> Response:
    token = request.cookies.get(COOKIE)
    if token:
        service.close_session(session, token)
    response = Response(status_code=204)
    response.delete_cookie(COOKIE, path="/")
    return response


@router.post("/reset", status_code=204)
def reset_password(body: ResetIn, session: SessionDep) -> Response:
    """Choisit un nouveau mot de passe avec le lien donné par l'administrateur."""
    try:
        done = service.reset_password(session, body.token, body.password)
    except passwords.WeakPassword as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if not done:
        raise HTTPException(
            status_code=404, detail="Lien expiré ou déjà utilisé : demande-en un nouveau."
        )
    return Response(status_code=204)


@router.put("/password", status_code=204)
def change_password(
    body: PasswordIn, request: Request, user: UserDep, session: SessionDep
) -> Response:
    """Change son mot de passe ; l'ancien est redemandé (session laissée ouverte, cookie volé)."""
    key = f"compte {user.id}"
    if login_attempts.blocked(key):
        raise HTTPException(status_code=429, detail=_TOO_MANY)
    # Compte créé avec un service (Google…) : pas encore de mot de passe à redemander.
    if user.password_hash is not None and not verify_password(
        body.current_password, user.password_hash
    ):
        login_attempts.fail(key)
        raise HTTPException(status_code=422, detail="Mot de passe actuel incorrect")
    login_attempts.reset(key)
    try:
        service.change_password(session, user, body.password, request.cookies.get(COOKIE))
    except passwords.WeakPassword as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return Response(status_code=204)


@router.get("/me", response_model=UserOut)
def me(user: UserDep) -> UserOut:
    return _out(user)


@router.put("/username", response_model=UserOut)
def set_username(body: UsernameIn, user: UserDep, session: SessionDep) -> UserOut:
    """Choisit ou change son pseudo (unique, sans tenir compte des majuscules ni des accents)."""
    try:
        service.set_username(session, user, body.username)
    except (service.BadUsername, service.UsernameTaken) as exc:
        raise _username_error(exc) from exc
    return _out(user)
