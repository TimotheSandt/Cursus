"""Réglages d'IA de chaque compte : connexions aux fournisseurs (secrets chiffrés), choix du
fournisseur utilisé, test de connexion ; et fournisseur des requêtes d'IA."""

import asyncio
import logging
import time
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.base import AIError, Provider
from app.ai.http import check_url_format
from app.ai.registry import Connection, Kind, build_provider, get_kind, kinds_for
from app.auth import crypto
from app.auth.routes import UserDep
from app.config import Settings, get_settings
from app.db import get_session
from app.models import AIConnection, User, UserSettings

router = APIRouter(prefix="/api/settings")
logger = logging.getLogger("cursus.ai")

# Échec d'un fournisseur d'IA. Pas 502/504 : derrière Cloudflare, ces réponses de l'origine
# sont remplacées par une page d'erreur Cloudflare et le message (la vraie cause) est perdu.
AI_FAILURE_STATUS = 424


def log_ai_failure(exc: AIError, provider: Provider, user_id: int, action: str) -> None:
    """Journalise l'échec d'un appel à l'IA (aussi pour les générations en arrière-plan)."""
    logger.warning(
        "Échec IA (%s, compte %s, fournisseur %s) : %s", action, user_id, provider.name, exc
    )


def ai_failure(exc: AIError, provider: Provider, user: User, action: str) -> HTTPException:
    """Journalise l'échec d'un appel à l'IA et le renvoie à l'utilisateur avec sa cause."""
    log_ai_failure(exc, provider, user.id, action)
    return HTTPException(status_code=AI_FAILURE_STATUS, detail=str(exc))


SessionDep = Annotated[Session, Depends(get_session)]
SettingsDep = Annotated[Settings, Depends(get_settings)]


def _user_settings(session: Session, user: User) -> UserSettings:
    found = session.get(UserSettings, user.id)
    if found is None:
        found = UserSettings(user_id=user.id)
        session.add(found)
    return found


def _rows(session: Session, user: User) -> dict[str, AIConnection]:
    rows = session.scalars(select(AIConnection).where(AIConnection.user_id == user.id))
    return {row.kind: row for row in rows}


def _connection(settings: Settings, row: AIConnection) -> Connection:
    secret = None
    if row.secret:
        try:
            secret = crypto.decrypt(settings.secret_key, row.secret)
        except crypto.KeyStoreError:
            secret = None  # secret illisible : traité comme absent, l'utilisateur le ressaisit
    return Connection(row.kind, row.model, row.base_url, secret)


def _connections(session: Session, settings: Settings, user: User) -> dict[str, Connection]:
    """Connexions du compte, dans l'ordre du catalogue. Une connexion devenue interdite (un
    abonnement sur un compte qui n'est plus administrateur) est ignorée."""
    rows = _rows(session, user)
    return {
        k.name: _connection(settings, rows[k.name])
        for k in kinds_for(user.is_admin)
        if k.name in rows
    }


def _active(stored: UserSettings, connections: dict[str, Connection], is_admin: bool) -> str | None:
    """Fournisseur choisi, ou à défaut la première connexion complète."""
    chosen = connections.get(stored.provider or "")
    if chosen is not None and chosen.is_complete(is_admin):
        return chosen.kind
    for name, conn in connections.items():
        if conn.is_complete(is_admin):
            return name
    return None


def get_provider(user: UserDep, session: SessionDep, settings: SettingsDep) -> Provider:
    """Fournisseur d'IA du compte qui fait la requête, avec ses propres secrets."""
    connections = _connections(session, settings, user)
    name = _active(_user_settings(session, user), connections, user.is_admin)
    if name is None:
        raise HTTPException(
            status_code=503,
            detail="Aucun fournisseur d'IA configuré : ajoute-en un dans Réglages.",
        )
    try:
        return build_provider(connections[name], user.is_admin)
    except AIError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


class KindOut(BaseModel):
    name: str
    label: str
    secret: str
    secret_label: str
    url_label: str | None
    default_url: str | None
    default_model: str
    help_url: str | None
    hint: str


class ConnectionOut(BaseModel):
    kind: str
    model: str
    base_url: str | None
    secret_hint: str | None  # 4 derniers caractères, pour reconnaître la clé
    complete: bool


class SettingsOut(BaseModel):
    provider: str | None
    kinds: list[KindOut]
    connections: list[ConnectionOut]
    can_store_keys: bool


class SettingsIn(BaseModel):
    provider: str


class ConnectionIn(BaseModel):
    """Connexion à créer ou modifier. secret absent : inchangé ; chaîne vide : supprimé."""

    model: str = Field(min_length=1, max_length=200, pattern=r"^\S+$")
    base_url: str | None = Field(default=None, max_length=500)
    secret: str | None = Field(default=None, max_length=4000, pattern=r"^\S*$")


class TestOut(BaseModel):
    ok: bool
    message: str


def _kind_out(kind: Kind) -> KindOut:
    return KindOut(**{field: getattr(kind, field) for field in KindOut.model_fields})


def _out(session: Session, settings: Settings, user: User) -> SettingsOut:
    connections = _connections(session, settings, user)
    return SettingsOut(
        provider=_active(_user_settings(session, user), connections, user.is_admin),
        kinds=[_kind_out(k) for k in kinds_for(user.is_admin)],
        connections=[
            ConnectionOut(
                kind=c.kind,
                model=c.model,
                base_url=c.base_url,
                secret_hint=c.secret[-4:] if c.secret else None,
                complete=c.is_complete(user.is_admin),
            )
            for c in connections.values()
        ],
        can_store_keys=bool(settings.secret_key),
    )


def _kind_or_404(name: str, user: User) -> Kind:
    kind = get_kind(name, user.is_admin)
    if kind is None:
        raise HTTPException(status_code=404, detail=f"Fournisseur inconnu : {name}")
    return kind


@router.get("", response_model=SettingsOut)
def read_settings(user: UserDep, session: SessionDep, settings: SettingsDep) -> SettingsOut:
    return _out(session, settings, user)


@router.put("", response_model=SettingsOut)
def update_settings(
    body: SettingsIn, user: UserDep, session: SessionDep, settings: SettingsDep
) -> SettingsOut:
    if body.provider not in _connections(session, settings, user):
        raise HTTPException(status_code=422, detail="Configure d'abord ce fournisseur.")
    _user_settings(session, user).provider = body.provider
    session.commit()
    return _out(session, settings, user)


@router.put("/connections/{name}", response_model=SettingsOut)
def save_connection(
    name: str, body: ConnectionIn, user: UserDep, session: SessionDep, settings: SettingsDep
) -> SettingsOut:
    kind = _kind_or_404(name, user)
    base_url = None
    if kind.url_label:
        if not body.base_url:
            raise HTTPException(status_code=422, detail="Adresse obligatoire.")
        try:
            base_url = check_url_format(body.base_url, public_only=not user.is_admin)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
    row = _rows(session, user).get(name)
    if row is None:
        if kind.secret == "required" and not body.secret:
            raise HTTPException(status_code=422, detail=f"{kind.secret_label} obligatoire.")
        row = AIConnection(user_id=user.id, kind=name)
        session.add(row)
    row.model = body.model
    row.base_url = base_url
    if body.secret == "":
        if kind.secret == "required":
            raise HTTPException(status_code=422, detail=f"{kind.secret_label} obligatoire.")
        row.secret = None
    elif body.secret is not None:
        try:
            row.secret = crypto.encrypt(settings.secret_key, body.secret)
        except crypto.KeyStoreError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
    session.commit()
    return _out(session, settings, user)


@router.delete("/connections/{name}", response_model=SettingsOut)
def delete_connection(
    name: str, user: UserDep, session: SessionDep, settings: SettingsDep
) -> SettingsOut:
    row = _rows(session, user).get(name)
    if row is None:
        raise HTTPException(status_code=404, detail="Connexion introuvable")
    session.delete(row)
    stored = _user_settings(session, user)
    if stored.provider == name:
        stored.provider = None
    session.commit()
    return _out(session, settings, user)


# Tests de connexion : un toutes les quelques secondes par compte, et réponse attendue vite
# (le test sert à vérifier clé et adresse, pas à attendre un modèle lent).
TEST_INTERVAL = 5.0
TEST_TIMEOUT = 60.0
_last_test: dict[int, float] = {}

_TEST_SCHEMA = {
    "type": "object",
    "properties": {"reponse": {"type": "string"}},
    "required": ["reponse"],
    "additionalProperties": False,
}


@router.post("/connections/{name}/test", response_model=TestOut)
async def test_connection(
    name: str, user: UserDep, session: SessionDep, settings: SettingsDep
) -> TestOut:
    """Petite requête réelle au fournisseur, pour vérifier secret, adresse et modèle."""
    _kind_or_404(name, user)
    conn = _connections(session, settings, user).get(name)
    if conn is None:
        raise HTTPException(status_code=404, detail="Connexion introuvable")
    now = time.monotonic()
    if now - _last_test.get(user.id, -TEST_INTERVAL) < TEST_INTERVAL:
        raise HTTPException(
            status_code=429, detail="Patiente quelques secondes avant un autre test."
        )
    # Une entrée par compte ayant testé récemment : les anciennes sont retirées.
    for user_id in [u for u, t in _last_test.items() if now - t >= TEST_INTERVAL]:
        del _last_test[user_id]
    _last_test[user.id] = now
    try:
        provider = build_provider(conn, user.is_admin)
        data = await asyncio.wait_for(
            provider.complete_json(
                "Tu réponds en JSON.", 'Réponds {"reponse": "ok"}.', _TEST_SCHEMA
            ),
            TEST_TIMEOUT,
        )
    except AIError as exc:
        return TestOut(ok=False, message=str(exc))
    except TimeoutError:
        return TestOut(ok=False, message=f"Pas de réponse en {TEST_TIMEOUT:.0f} s.")
    if not isinstance(data, dict) or "reponse" not in data:
        return TestOut(ok=False, message="Réponse reçue, mais pas au format JSON demandé.")
    return TestOut(ok=True, message=f"Connexion réussie avec {conn.model}.")
