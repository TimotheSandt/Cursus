"""Réglages d'IA de chaque compte (fournisseur, clés chiffrées) et fournisseur des requêtes."""

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.ai.base import AIError, Provider
from app.ai.registry import UserKeys, build_provider, default_provider, list_providers
from app.auth import crypto
from app.auth.routes import UserDep
from app.config import Settings, get_settings
from app.db import get_session
from app.models import User, UserSettings

router = APIRouter(prefix="/api/settings")
logger = logging.getLogger("cursus.ai")

# Échec d'un fournisseur d'IA. Pas 502/504 : derrière Cloudflare, ces réponses de l'origine
# sont remplacées par une page d'erreur Cloudflare et le message (la vraie cause) est perdu.
AI_FAILURE_STATUS = 424


def ai_failure(exc: AIError, provider: Provider, user: User, action: str) -> HTTPException:
    """Journalise l'échec d'un appel à l'IA et le renvoie à l'utilisateur avec sa cause."""
    logger.warning(
        "Échec IA (%s, compte %s, fournisseur %s) : %s", action, user.id, provider.name, exc
    )
    return HTTPException(status_code=AI_FAILURE_STATUS, detail=str(exc))


SessionDep = Annotated[Session, Depends(get_session)]
SettingsDep = Annotated[Settings, Depends(get_settings)]

KEY_FIELDS = {"anthropic": "anthropic_api_key", "gemini": "gemini_api_key"}


def _user_settings(session: Session, user: User) -> UserSettings:
    found = session.get(UserSettings, user.id)
    if found is None:
        found = UserSettings(user_id=user.id)
        session.add(found)
    return found


def _keys(settings: Settings, stored: UserSettings) -> UserKeys:
    def read(value: str | None) -> str | None:
        if not value:
            return None
        try:
            return crypto.decrypt(settings.secret_key, value)
        except crypto.KeyStoreError:
            return None  # clé illisible : traitée comme absente, l'utilisateur la ressaisit

    return UserKeys(anthropic=read(stored.anthropic_api_key), gemini=read(stored.gemini_api_key))


def get_provider(user: UserDep, session: SessionDep, settings: SettingsDep) -> Provider:
    """Fournisseur d'IA du compte qui fait la requête, avec ses propres clés."""
    stored = _user_settings(session, user)
    keys = _keys(settings, stored)
    name = stored.provider or default_provider(settings, user.is_admin, keys)
    try:
        return build_provider(name, settings, user.is_admin, keys)
    except AIError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


class ProviderOut(BaseModel):
    name: str
    label: str
    configured: bool
    model: str
    user_key: str | None


class KeyStatus(BaseModel):
    name: str
    is_set: bool
    hint: str | None  # 4 derniers caractères, pour reconnaître la clé


class SettingsOut(BaseModel):
    provider: str
    providers: list[ProviderOut]
    keys: list[KeyStatus]
    can_store_keys: bool


class SettingsIn(BaseModel):
    provider: str


class KeysIn(BaseModel):
    """Clés à enregistrer. Absente : inchangée ; chaîne vide : supprimée."""

    anthropic: str | None = Field(default=None, max_length=300, pattern=r"^\S*$")
    gemini: str | None = Field(default=None, max_length=300, pattern=r"^\S*$")


def _out(session: Session, settings: Settings, user: User) -> SettingsOut:
    stored = _user_settings(session, user)
    keys = _keys(settings, stored)
    return SettingsOut(
        provider=stored.provider or default_provider(settings, user.is_admin, keys),
        providers=[ProviderOut(**vars(p)) for p in list_providers(settings, user.is_admin, keys)],
        keys=[
            KeyStatus(name=name, is_set=bool(value), hint=value[-4:] if value else None)
            for name, value in (("anthropic", keys.anthropic), ("gemini", keys.gemini))
        ],
        can_store_keys=bool(settings.secret_key),
    )


@router.get("", response_model=SettingsOut)
def read_settings(user: UserDep, session: SessionDep, settings: SettingsDep) -> SettingsOut:
    return _out(session, settings, user)


@router.put("", response_model=SettingsOut)
def update_settings(
    body: SettingsIn, user: UserDep, session: SessionDep, settings: SettingsDep
) -> SettingsOut:
    stored = _user_settings(session, user)
    known = {p.name for p in list_providers(settings, user.is_admin, _keys(settings, stored))}
    if body.provider not in known:
        raise HTTPException(status_code=422, detail=f"Fournisseur inconnu : {body.provider}")
    stored.provider = body.provider
    session.commit()
    return _out(session, settings, user)


@router.put("/keys", response_model=SettingsOut)
def update_keys(
    body: KeysIn, user: UserDep, session: SessionDep, settings: SettingsDep
) -> SettingsOut:
    stored = _user_settings(session, user)
    for name, field in KEY_FIELDS.items():
        value = getattr(body, name)
        if value is None:
            continue
        if value == "":
            setattr(stored, field, None)
            continue
        try:
            setattr(stored, field, crypto.encrypt(settings.secret_key, value))
        except crypto.KeyStoreError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
    session.commit()
    return _out(session, settings, user)
