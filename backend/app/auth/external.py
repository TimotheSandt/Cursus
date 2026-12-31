"""Connexion avec un service extérieur (ACC-10) : Google, GitHub ou Discord, en OAuth 2 (code +
PKCE).

L'administrateur configure chaque service dans l'espace admin ; un service non configuré n'est
proposé nulle part. On ne garde que l'identifiant du compte chez le service (`sub`, `id`) et son
e-mail : jamais les jetons, inutiles une fois la personne reconnue.

Cursus ne vérifie pas les e-mails des comptes créés avec un mot de passe : la même adresse ne
prouve donc pas que c'est la même personne. Un compte existant n'est jamais relié tout seul, il
faut d'abord s'y connecter avec son mot de passe (`Pending`, puis `attach`).
"""

import base64
import hashlib
import secrets
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal
from urllib.parse import urlencode

import httpx2
from pydantic import BaseModel, ValidationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth import crypto, service
from app.auth.security import new_token
from app.claude_app.oauth import base_url
from app.config import Settings
from app.models import LoginIdentity, LoginProvider, User

Kind = Literal["google", "github", "discord"]
# Pourquoi la connexion n'a pas abouti ; le site en fait un message (lib/loginServices.ts).
Failure = Literal[
    "annule",
    "expire",
    "echec",
    "email",
    "ferme",
    "suspendu",
    "autre-compte",
    "deja-relie",
    "autre-service",
]
FLOW_TTL = 10 * 60
PENDING_TTL = 15 * 60
# Tient dans un cookie (4 Ko) une fois chiffré, avec la demande de l'app Claude en entier.
MAX_NEXT = 2300
_TIMEOUT = httpx2.Timeout(10.0)
# Remplaçable dans les tests (httpx2.MockTransport).
transport: httpx2.BaseTransport | None = None


class LoginRefused(Exception):
    def __init__(self, reason: Failure) -> None:
        super().__init__(reason)
        self.reason: Failure = reason


@dataclass(frozen=True)
class Identity:
    """Personne reconnue par le service, avec un e-mail qu'il a vérifié."""

    subject: str
    email: str


def _verified(subject: object, email: object, verified: object) -> Identity:
    if not isinstance(subject, str | int) or isinstance(subject, bool) or not str(subject):
        raise LoginRefused("echec")
    if verified is not True or not isinstance(email, str) or "@" not in email or len(email) > 320:
        raise LoginRefused("email")
    return Identity(str(subject), service.normalize_email(email))


Get = Callable[[str], Any]


def _google(get: Get) -> Identity:
    me = get("https://openidconnect.googleapis.com/v1/userinfo")
    return _verified(me.get("sub"), me.get("email"), me.get("email_verified"))


def _github(get: Get) -> Identity:
    me = get("https://api.github.com/user")
    # L'e-mail du profil est choisi librement : seule cette liste dit lequel est vérifié.
    main: dict[str, Any] = next(
        (e for e in get("https://api.github.com/user/emails") if e.get("primary")), {}
    )
    return _verified(me.get("id"), main.get("email"), main.get("verified"))


def _discord(get: Get) -> Identity:
    me = get("https://discord.com/api/v10/users/@me")
    return _verified(me.get("id"), me.get("email"), me.get("verified"))


@dataclass(frozen=True)
class Service:
    label: str
    authorize_url: str
    token_url: str
    scope: str
    identity: Callable[[Get], Identity]
    # Page où l'administrateur crée l'accès.
    console_url: str
    extra: tuple[tuple[str, str], ...] = ()


SERVICES: dict[Kind, Service] = {
    "google": Service(
        "Google",
        "https://accounts.google.com/o/oauth2/v2/auth",
        "https://oauth2.googleapis.com/token",
        "openid email",
        _google,
        "https://console.cloud.google.com/auth/clients",
        (("prompt", "select_account"),),
    ),
    "github": Service(
        "GitHub",
        "https://github.com/login/oauth/authorize",
        "https://github.com/login/oauth/access_token",
        "user:email",
        _github,
        "https://github.com/settings/developers",
    ),
    "discord": Service(
        "Discord",
        "https://discord.com/oauth2/authorize",
        "https://discord.com/api/oauth2/token",
        "identify email",
        _discord,
        "https://discord.com/developers/applications",
    ),
}


# --- Services configurés ----------------------------------------------------------------------


def callback_url(settings: Settings, kind: Kind) -> str:
    """Adresse de retour, à recopier telle quelle chez le service."""
    return f"{base_url(settings)}/api/auth/external/{kind}/callback"


def credentials(session: Session, settings: Settings, kind: Kind) -> tuple[str, str] | None:
    """Identifiant et secret du service ; None s'il n'est pas configuré, ou si le secret n'est
    plus lisible (SECRET_KEY changée)."""
    row = session.get(LoginProvider, kind)
    if row is None:
        return None
    try:
        return row.client_id, crypto.decrypt(settings.secret_key, row.secret)
    except crypto.KeyStoreError:
        return None


def available(session: Session, settings: Settings) -> list[Kind]:
    return [kind for kind in SERVICES if credentials(session, settings, kind)]


def credentials_refused(settings: Settings, kind: Kind, client_id: str, secret: str) -> bool:
    """Le service dit-il que cet identifiant ou ce secret est faux ? Demandé avec un code
    inventé : il répond « code invalide » si l'accès est bon. Sans réponse claire : False."""
    try:
        body = _token_request(settings, kind, (client_id, secret), "verification", new_token())
    except (httpx2.HTTPError, ValueError):
        return False
    return isinstance(body, dict) and body.get("error") in (
        "invalid_client",
        "incorrect_client_credentials",
    )


# --- Aller chez le service et en revenir ------------------------------------------------------


class Flow(BaseModel):
    """Connexion en cours, gardée chiffrée dans un cookie du navigateur qui l'a commencée."""

    kind: Kind
    state: str
    verifier: str
    next: str
    # Compte déjà connecté qui relie ce service (Réglages) ; None : connexion.
    user_id: int | None
    expires: float


class Pending(BaseModel):
    """Personne reconnue par un service, dont l'e-mail est déjà celui d'un compte : à relier
    après connexion à ce compte avec son mot de passe."""

    kind: Kind
    subject: str
    email: str
    next: str
    expires: float


def seal(settings: Settings, value: Flow | Pending) -> str:
    return crypto.encrypt(settings.secret_key, value.model_dump_json())


def unseal[T: (Flow, Pending)](settings: Settings, model: type[T], raw: str | None) -> T | None:
    if not raw:
        return None
    try:
        value = model.model_validate_json(crypto.decrypt(settings.secret_key, raw))
    except (crypto.KeyStoreError, ValidationError):
        return None
    return value if value.expires > time.time() else None


def safe_next(target: str) -> str:
    """Page du site seulement (l'adresse du site est ajoutée devant). Un navigateur
    l'encode en ASCII : refuser le reste garde la taille du cookie prévisible."""
    ok = target.startswith("/") and target.isascii() and target.isprintable()
    return target if ok else "/"


def begin(
    session: Session, settings: Settings, kind: Kind, target: str, user_id: int | None
) -> tuple[str, Flow] | None:
    """Adresse du service où envoyer le navigateur ; None si le service n'est pas configuré."""
    access = credentials(session, settings, kind)
    if access is None:
        return None
    flow = Flow(
        kind=kind,
        state=new_token(),
        verifier=secrets.token_urlsafe(48),
        next=safe_next(target),
        user_id=user_id,
        expires=time.time() + FLOW_TTL,
    )
    digest = hashlib.sha256(flow.verifier.encode()).digest()
    query = {
        "client_id": access[0],
        "redirect_uri": callback_url(settings, kind),
        "response_type": "code",
        "scope": SERVICES[kind].scope,
        "state": flow.state,
        "code_challenge": base64.urlsafe_b64encode(digest).rstrip(b"=").decode(),
        "code_challenge_method": "S256",
        **dict(SERVICES[kind].extra),
    }
    return f"{SERVICES[kind].authorize_url}?{urlencode(query)}", flow


def _client() -> httpx2.Client:
    return httpx2.Client(
        timeout=_TIMEOUT,
        transport=transport,
        headers={"Accept": "application/json", "User-Agent": "Cursus"},
    )


def _token_request(
    settings: Settings, kind: Kind, access: tuple[str, str], code: str, verifier: str
) -> Any:
    form = {
        "grant_type": "authorization_code",
        "client_id": access[0],
        "client_secret": access[1],
        "code": code,
        "code_verifier": verifier,
        "redirect_uri": callback_url(settings, kind),
    }
    with _client() as client:
        return client.post(SERVICES[kind].token_url, data=form).json()


def identify(session: Session, settings: Settings, flow: Flow, code: str) -> Identity:
    """Échange le code contre l'identité de la personne. Lève LoginRefused."""
    access = credentials(session, settings, flow.kind)
    if access is None:
        raise LoginRefused("echec")
    try:
        token = _token_request(settings, flow.kind, access, code, flow.verifier)["access_token"]
        with _client() as client:

            def get(url: str) -> Any:
                response = client.get(url, headers={"Authorization": f"Bearer {token}"})
                response.raise_for_status()
                return response.json()

            return SERVICES[flow.kind].identity(get)
    except (httpx2.HTTPError, ValueError, KeyError, TypeError, AttributeError) as exc:
        raise LoginRefused("echec") from exc


# --- Comptes reliés ---------------------------------------------------------------------------


def identities(session: Session, user: User) -> dict[str, LoginIdentity]:
    rows = session.scalars(select(LoginIdentity).where(LoginIdentity.user_id == user.id))
    return {row.kind: row for row in rows}


def _owner(session: Session, kind: Kind, subject: str) -> User | None:
    return session.scalar(
        select(User)
        .join(LoginIdentity, LoginIdentity.user_id == User.id)
        .where(LoginIdentity.kind == kind, LoginIdentity.subject == subject)
    )


def attach(session: Session, user: User, kind: Kind, identity: Identity) -> None:
    """Relie le service au compte. Lève LoginRefused s'il sert déjà à un autre compte, ou si le
    compte en a déjà un autre du même service."""
    owner = _owner(session, kind, identity.subject)
    if owner is not None:
        if owner.id == user.id:
            return
        raise LoginRefused("autre-compte")
    if kind in identities(session, user):
        raise LoginRefused("deja-relie")
    session.add(
        LoginIdentity(kind=kind, subject=identity.subject, email=identity.email, user_id=user.id)
    )
    try:
        session.commit()
    except IntegrityError as exc:  # relié au même moment ailleurs
        session.rollback()
        raise LoginRefused("autre-compte") from exc


def sign_in(session: Session, settings: Settings, flow: Flow, identity: Identity) -> User | Pending:
    """Compte de cette personne, créé au besoin ; Pending si son e-mail est celui d'un compte
    qui n'est pas relié. Lève LoginRefused."""
    user = _owner(session, flow.kind, identity.subject)
    if user is not None:
        if user.suspended:
            raise LoginRefused("suspendu")
        return user
    same_email = session.scalar(select(User).where(User.email == identity.email))
    if same_email is not None:
        if same_email.password_hash is None:  # rien à taper : relier depuis Réglages
            raise LoginRefused("autre-service")
        return Pending(
            kind=flow.kind,
            subject=identity.subject,
            email=identity.email,
            next=flow.next,
            expires=time.time() + PENDING_TTL,
        )
    if not service.registration_open(session, settings):
        raise LoginRefused("ferme")
    try:
        # Sans mot de passe ni pseudo : le site demande le pseudo juste après.
        user = service.create_account(session, settings, identity.email, None, None)
        session.add(
            LoginIdentity(
                kind=flow.kind, subject=identity.subject, email=identity.email, user_id=user.id
            )
        )
        session.commit()
    except (service.EmailTaken, IntegrityError) as exc:  # deux créations au même moment
        session.rollback()
        raise LoginRefused("echec") from exc
    return user


def can_detach(session: Session, settings: Settings, user: User, kind: Kind) -> bool:
    """Il doit rester un moyen de se connecter : un mot de passe ou un autre service."""
    others = identities(session, user).keys() - {kind}
    return user.password_hash is not None or bool(others & set(available(session, settings)))
