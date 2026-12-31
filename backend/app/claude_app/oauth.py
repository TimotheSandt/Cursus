"""Autorisation OAuth 2.1 (code + PKCE) : l'app d'IA de l'élève (Claude, Codex, Gemini, Mistral ou
une autre) obtient un accès à un compte Cursus.

Toute app compatible peut demander (`apps.py`) ; ce qui protège l'élève, c'est que le code ne part
qu'à une adresse annoncée à l'enregistrement, le PKCE, et son accord sur la page /connexion-app, qui
montre où part l'accès.

L'accès ne vaut que pour les outils du connecteur (`/api/mcp`), jamais pour le reste de l'API,
qui ne lit que le cookie de session. Seules les empreintes des jetons sont en base.
"""

import base64
import hashlib
import secrets
import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Literal
from urllib.parse import urlencode

from pydantic import BaseModel, Field
from sqlalchemy import and_, delete, or_, select, update
from sqlalchemy.orm import Session

from app.auth.security import new_token, token_hash
from app.claude_app import apps
from app.claude_app.desk import desk
from app.config import Settings
from app.models import ClaudeGrant, User

SCOPE = "cours"
ACCESS_TTL = timedelta(hours=1)
# Prolongé à chaque renouvellement : l'accès tombe après 90 jours sans s'en servir.
REFRESH_TTL = timedelta(days=90)
# Un renouvellement dont la réponse s'est perdue (ou lancé deux fois) peut se refaire.
REFRESH_GRACE = timedelta(minutes=2)
CODE_TTL = 300.0
# Connexions gardées par compte (une par appareil ou app) : la plus ancienne est retirée.
MAX_GRANTS = 10
AUTH_METHODS = ("none", "client_secret_basic", "client_secret_post")


class OAuthError(Exception):
    """Refus au format OAuth (RFC 6749, 5.2)."""

    def __init__(self, code: str, description: str) -> None:
        super().__init__(description)
        self.code = code
        self.description = description


def base_url(settings: Settings) -> str:
    """Adresse publique de l'API : celle du site, sauf en développement (deux ports)."""
    return (settings.public_api_url or settings.cors_origins[0]).rstrip("/")


def web_url(settings: Settings) -> str:
    return settings.cors_origins[0].rstrip("/")


def mcp_url(settings: Settings) -> str:
    return f"{base_url(settings)}/api/mcp"


def issuer(settings: Settings) -> str:
    return f"{base_url(settings)}/api/oauth"


def server_metadata(settings: Settings) -> dict[str, object]:
    root = issuer(settings)
    return {
        "issuer": root,
        "authorization_endpoint": f"{web_url(settings)}/connexion-app",
        "token_endpoint": f"{root}/token",
        "registration_endpoint": f"{root}/register",
        "response_types_supported": ["code"],
        "grant_types_supported": ["authorization_code", "refresh_token"],
        "code_challenge_methods_supported": ["S256"],
        "token_endpoint_auth_methods_supported": list(AUTH_METHODS),
        # Exigé par Gemini CLI, vérifié par Codex et ChatGPT (RFC 9207).
        "authorization_response_iss_parameter_supported": True,
        "scopes_supported": [SCOPE],
    }


def resource_metadata(settings: Settings) -> dict[str, object]:
    return {
        "resource": mcp_url(settings),
        "authorization_servers": [issuer(settings)],
        "scopes_supported": [SCOPE],
        "bearer_methods_supported": ["header"],
        "resource_name": "Cursus",
    }


UNKNOWN_APP = (
    "Cette demande ne correspond à aucune app enregistrée : rien n'a été autorisé. Reprends la "
    "connexion depuis ton app."
)


class AuthorizeIn(BaseModel):
    """Demande de l'app, transmise par la page d'accord."""

    response_type: Literal["code"]
    client_id: str = Field(max_length=1000)
    redirect_uri: str = Field(max_length=apps.MAX_URI)
    code_challenge: str = Field(min_length=43, max_length=128)
    code_challenge_method: Literal["S256"]
    state: str | None = Field(default=None, max_length=2000)
    resource: str | None = Field(default=None, max_length=500)
    # False : l'élève refuse.
    approve: bool = True


@dataclass(frozen=True)
class _Code:
    user_id: int
    client_id: str
    redirect_uri: str
    challenge: str
    expires: float
    # Nom de l'app, montré dans Réglages.
    app: str


# Codes en attente d'échange, par empreinte (en mémoire : un seul processus, 5 minutes).
_codes: dict[str, _Code] = {}


def authorize(settings: Settings, user: User, body: AuthorizeIn) -> str:
    """Adresse où renvoyer le navigateur, avec un code à usage unique (ou le refus)."""
    app = apps.identify(settings, body.client_id, body.redirect_uri)
    if app is None:
        raise OAuthError("invalid_request", UNKNOWN_APP)
    if body.resource is not None and body.resource.rstrip("/") != mcp_url(settings):
        raise OAuthError("invalid_target", "Cette demande vise un autre site que celui-ci.")
    if not body.approve:
        params = {"error": "access_denied"}
    else:
        now = time.monotonic()
        for key in [k for k, c in _codes.items() if c.expires < now]:
            del _codes[key]
        code = new_token()
        _codes[token_hash(code)] = _Code(
            user.id,
            body.client_id,
            body.redirect_uri,
            body.code_challenge,
            now + CODE_TTL,
            app.name,
        )
        params = {"code": code}
    if body.state is not None:
        params["state"] = body.state
    params["iss"] = issuer(settings)
    return f"{body.redirect_uri}{'&' if '?' in body.redirect_uri else '?'}{urlencode(params)}"


def check_client(settings: Settings, client_id: str, secret: str | None) -> None:
    """Une app enregistrée avec un secret doit le redonner avec chaque demande de jeton."""
    client = apps.client_of(settings, client_id)
    if client is None or (
        client.has_secret
        and not secrets.compare_digest(
            (secret or "").encode(), apps.client_secret(settings, client_id).encode()
        )
    ):
        raise OAuthError("invalid_client", "App inconnue : reconnecte Cursus dans ton app.")


def _challenge(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode()).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode()


def _issue(grant: ClaudeGrant) -> dict[str, object]:
    """Nouveaux jetons de cet accès (les précédents ne valent plus)."""
    access, refresh = new_token(), new_token()
    now = datetime.now(UTC)
    grant.access_hash, grant.access_expires_at = token_hash(access), now + ACCESS_TTL
    grant.refresh_hash, grant.refresh_expires_at = token_hash(refresh), now + REFRESH_TTL
    return {
        "access_token": access,
        "token_type": "Bearer",
        "expires_in": int(ACCESS_TTL.total_seconds()),
        "refresh_token": refresh,
        "scope": SCOPE,
    }


def exchange_code(
    session: Session, code: str, verifier: str, redirect_uri: str, client_id: str
) -> dict[str, object]:
    # Retiré tout de suite : un code ne sert qu'une fois, même si l'échange échoue.
    found = _codes.pop(token_hash(code), None)
    if (
        found is None
        or found.expires < time.monotonic()
        or found.redirect_uri != redirect_uri
        or found.client_id != client_id
        or not secrets.compare_digest(_challenge(verifier), found.challenge)
    ):
        raise OAuthError("invalid_grant", "Code invalide ou expiré.")
    user = session.get(User, found.user_id)
    if user is None or user.suspended:
        raise OAuthError("invalid_grant", "Compte introuvable.")
    now = datetime.now(UTC)
    session.execute(delete(ClaudeGrant).where(ClaudeGrant.refresh_expires_at < now))
    old = list(
        session.scalars(
            select(ClaudeGrant)
            .where(ClaudeGrant.user_id == found.user_id)
            .order_by(ClaudeGrant.last_used_at.desc(), ClaudeGrant.id.desc())
        )
    )
    for extra in old[MAX_GRANTS - 1 :]:
        session.delete(extra)
    grant = ClaudeGrant(
        user_id=found.user_id,
        client=found.app[:80],
        last_used_at=now,
    )
    tokens = _issue(grant)
    session.add(grant)
    session.commit()
    return tokens


def refresh(session: Session, token: str) -> dict[str, object]:
    now, sent = datetime.now(UTC), token_hash(token)
    known = session.scalar(
        select(ClaudeGrant.id).where(
            or_(
                ClaudeGrant.refresh_hash == sent,
                and_(
                    ClaudeGrant.previous_refresh_hash == sent,
                    ClaudeGrant.refreshed_at > now - REFRESH_GRACE,
                ),
            ),
            ClaudeGrant.refresh_expires_at > now,
        )
    )
    # Relu sous verrou : deux renouvellements simultanés passent l'un après l'autre.
    grant = (
        session.get(ClaudeGrant, known, with_for_update=True, populate_existing=True)
        if known is not None
        else None
    )
    user = session.get(User, grant.user_id) if grant is not None else None
    if (
        grant is None
        or sent not in (grant.refresh_hash, grant.previous_refresh_hash)
        or user is None
        or user.suspended
    ):
        raise OAuthError("invalid_grant", "Connexion expirée : reconnecte Cursus dans ton app.")
    # Le jeton remplacé en premier garde son délai : le délai ne se prolonge pas tout seul.
    if sent == grant.refresh_hash:
        grant.previous_refresh_hash, grant.refreshed_at = sent, now
    tokens = _issue(grant)
    session.commit()
    return tokens


def user_for_access(session: Session, token: str) -> tuple[User, str] | None:
    """Compte de ce jeton, et nom de l'app qui s'en sert."""
    now = datetime.now(UTC)
    grant = session.scalar(
        select(ClaudeGrant).where(
            ClaudeGrant.access_hash == token_hash(token), ClaudeGrant.access_expires_at > now
        )
    )
    user = session.get(User, grant.user_id) if grant is not None else None
    if grant is None or user is None or user.suspended:
        return None
    client = grant.client
    session.execute(update(ClaudeGrant).where(ClaudeGrant.id == grant.id).values(last_used_at=now))
    session.commit()
    return user, client


def grants(session: Session, user_id: int) -> list[ClaudeGrant]:
    now = datetime.now(UTC)
    stmt = (
        select(ClaudeGrant)
        .where(ClaudeGrant.user_id == user_id, ClaudeGrant.refresh_expires_at > now)
        .order_by(ClaudeGrant.last_used_at.desc())
    )
    return list(session.scalars(stmt))


def disconnect(session: Session, user_id: int) -> None:
    """Coupe l'accès de toutes les apps d'IA à ce compte, et arrête ce qu'elles écrivaient."""
    for key in [k for k, c in list(_codes.items()) if c.user_id == user_id]:
        _codes.pop(key, None)
    session.execute(delete(ClaudeGrant).where(ClaudeGrant.user_id == user_id))
    session.commit()
    desk.stop_account(user_id)
