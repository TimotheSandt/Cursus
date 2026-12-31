"""Réglages d'IA de chaque compte : connexions aux fournisseurs (secrets chiffrés, plusieurs
par type), choix d'une IA et d'un modèle par rôle (voir roles.py), test de connexion ; et IA
des requêtes."""

import asyncio
import logging
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, replace
from functools import partial
from typing import Annotated, Any, Literal, Self

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai import sharing
from app.ai.base import AIError, AIUnavailable, Provider
from app.ai.fallback import FallbackProvider, fallback_order
from app.ai.http import check_url_format
from app.ai.options import CourseAIOptions, RoleIn, check_levels
from app.ai.registry import (
    SHAREABLE,
    Connection,
    Kind,
    build_provider,
    get_kind,
    kinds_for,
    known_models,
    list_models,
)
from app.ai.roles import (
    DEFAULT_GENERATION_UNIT,
    DEFAULT_REVIEW_SCOPE,
    GENERATION_UNITS,
    LEVELS,
    MAX_REVIEW_ITERATIONS,
    REVIEW_SCOPES,
    ROLES,
    USES,
    AISet,
    GenerationUnit,
    LabeledProvider,
    LevelName,
    ReviewScope,
    level_range,
)
from app.auth import crypto
from app.auth.routes import UserDep
from app.config import Settings, get_settings
from app.db import get_session, get_session_factory
from app.models import AIConnection, AIFallback, AIRole, User, UserSettings
from app.usage import meter
from app.usage.meter import Meter
from app.usage.pricing import FREE_KINDS, Price, find_price
from app.usage.service import custom_prices

router = APIRouter(prefix="/api/settings")

# Connexions par compte : de quoi couvrir plusieurs clés et tunnels, sans table sans fin.
MAX_CONNECTIONS = 20
# IA de secours classées par compte (plusieurs modèles par connexion).
MAX_FALLBACKS = 40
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
FactoryDep = Annotated[Callable[[], Session], Depends(get_session_factory)]


def _read_user_settings(session: Session, user: User) -> UserSettings:
    """Réglages du compte, ou ceux par défaut sans les enregistrer : lire les IA d'un compte
    (parfois pour un autre, voir pool.py) ne laisse pas d'écriture en attente en base."""
    return session.get(UserSettings, user.id) or UserSettings(
        user_id=user.id,
        light_min_level="debutant",
        light_max_level="debutant",
        light_auto=True,
        review_auto=True,
        review_iterations=1,
        review_scope=DEFAULT_REVIEW_SCOPE,
        generation_unit=DEFAULT_GENERATION_UNIT,
        fallback_enabled=True,
        fallback_up=False,
    )


def _user_settings(session: Session, user: User) -> UserSettings:
    """Réglages du compte, à modifier."""
    found = _read_user_settings(session, user)
    session.add(found)  # sans effet s'ils viennent de la base
    return found


def _rows(session: Session, user: User) -> list[AIConnection]:
    stmt = select(AIConnection).where(AIConnection.user_id == user.id).order_by(AIConnection.id)
    return list(session.scalars(stmt))


def _connection(settings: Settings, row: AIConnection) -> Connection:
    secret = None
    if row.secret:
        try:
            secret = crypto.decrypt(settings.secret_key, row.secret)
        except crypto.KeyStoreError:
            secret = None  # secret illisible : traité comme absent, l'utilisateur le ressaisit
    return Connection(row.kind, row.model, row.base_url, secret)


def _connections(session: Session, settings: Settings, user: User) -> dict[int, Connection]:
    """Connexions du compte par id, dans l'ordre de création, puis celles que des amis partagent
    avec lui (acceptées). Une connexion devenue interdite (un abonnement sur un compte qui n'est
    plus administrateur) est ignorée."""
    allowed = {k.name for k in kinds_for(user.is_admin)}
    out = {
        row.id: _connection(settings, row) for row in _rows(session, user) if row.kind in allowed
    }
    for share, row, owner in sharing.received(session, user.id):
        if share.accepted_at is not None:
            shared = sharing.shared_by(session, share, owner)
            out[row.id] = replace(
                _connection(settings, row), shared=shared, model=sharing.lent_model(share, row)
            )
    for conn_id, conn in out.items():
        if conn.kind == "ovh_gpu" and conn.shared is None:
            out[conn_id] = _gpu_session(session, settings, conn_id, conn)
    return out


def _gpu_session(
    session: Session, settings: Settings, conn_id: int, conn: Connection
) -> Connection:
    """Connexion « ovh_gpu » : adresse, clé et nom servi de sa session en cours (s'il y en a)."""
    from app.cloud import service as cloud

    job = cloud.live_session(session, conn_id)
    if job is None or not job.secret or not job.model:
        return replace(conn, base_url=None, secret=None)
    try:
        key = crypto.decrypt(settings.secret_key, job.secret)
    except crypto.KeyStoreError:
        return replace(conn, base_url=None, secret=None)
    return replace(conn, base_url=job.endpoint, secret=key, model=cloud.served_name(job.model))


def _labels(session: Session, user: User) -> dict[int, str]:
    labels = {row.id: row.label for row in _rows(session, user)}
    for _, row, owner in sharing.received(session, user.id):
        label = Connection(row.kind, row.model, None, None).kind_label
        labels[row.id] = f"{label} (de {owner.username})"
    return labels


def _roles(session: Session, user: User) -> dict[str, AIRole]:
    """IA choisies pour les rôles (main, light, review)."""
    return {name: row for name, row in _role_rows(session, user).items() if name in ROLES}


def _uses(session: Session, user: User) -> dict[str, AIRole]:
    """IA par défaut des assistants (roles.USES)."""
    return {name: row for name, row in _role_rows(session, user).items() if name in USES}


def _role_rows(session: Session, user: User) -> dict[str, AIRole]:
    rows = session.scalars(select(AIRole).where(AIRole.user_id == user.id))
    return {row.role: row for row in rows}


def _allowed(conn: Connection, model: str | None) -> bool:
    return conn.shared is None or not model or conn.shared.rule.allows(model)


def _check_model(conn: Connection, model: str | None) -> None:
    """422 si l'ami qui prête cette connexion ne permet pas ce modèle."""
    if conn.shared is not None and model and not _allowed(conn, model):
        raise HTTPException(status_code=422, detail=sharing.refused_model(conn.shared.owner, model))


@dataclass(frozen=True)
class _Choice:
    connection_id: int
    model: str


def _resolve(
    roles: dict[str, AIRole], connections: dict[int, Connection], is_admin: bool
) -> dict[str, _Choice]:
    """IA réellement utilisée pour chaque rôle. Un rôle qui vise une connexion incomplète
    n'est pas utilisé ; à défaut, l'IA principale est la première connexion complète."""
    out: dict[str, _Choice] = {}
    for name, row in roles.items():
        conn = connections.get(row.connection_id)
        if conn is not None and conn.is_complete(is_admin):
            out[name] = _Choice(row.connection_id, row.model or conn.model)
    if "main" not in out:
        for conn_id, conn in connections.items():
            if conn.is_complete(is_admin):
                out["main"] = _Choice(conn_id, conn.model)
                break
    return out


def _name(
    connection_id: int, connections: dict[int, Connection], labels: dict[int, str], user: User
) -> str:
    """Nom affiché d'une connexion : son nom, sinon celui du fournisseur."""
    conn = connections[connection_id]
    kind = get_kind(conn.kind, user.is_admin)
    return labels.get(connection_id) or (kind.label if kind else conn.kind)


def _build(
    choice: _Choice,
    connections: dict[int, Connection],
    labels: dict[int, str],
    user: User,
    factory: Callable[[], Session] | None = None,
) -> LabeledProvider:
    conn = connections[choice.connection_id]
    if conn.kind != "ovh_gpu":  # une session GPU ne sert que son modèle
        conn = replace(conn, model=choice.model)
    name = _name(choice.connection_id, connections, labels, user)
    provider: Provider
    if conn.kind == "ovh_gpu" and not conn.base_url and user.is_admin and conn.shared is None:
        # Session pas prête : l'appel attend une session en démarrage, sinon échoue (GPU-03).
        from app.cloud.ondemand import GpuOnDemandProvider
        from app.config import get_settings
        from app.db import get_sessionmaker

        provider = GpuOnDemandProvider(
            factory or get_sessionmaker(), user.id, choice.connection_id, get_settings()
        )
    else:
        provider = build_provider(conn, user.is_admin)
    usage = (
        Meter(factory, user.id, conn.kind, name, conn.model, choice.connection_id)
        if factory
        else None
    )
    if conn.shared is not None:
        shared = conn.shared
        price = find_price(choice.model, shared.prices)
        # OpenRouter donne lui-même le coût réel.
        if shared.lent and price is None and conn.kind != "openrouter":
            raise AIError(
                f"{name} : pas encore de tarif connu pour {choice.model}, donc pas de limite "
                "possible. Les tarifs se mettent à jour tout seuls plusieurs fois par jour. En "
                f"attendant, choisis un autre modèle, ou demande à {shared.owner} d'indiquer "
                "son tarif (page Coûts)."
            )
        if factory is None and not shared.rule.allows(choice.model):
            # Aperçu des réglages. En vrai, le Guard refuse l'appel et les IA de secours prennent
            # le relais.
            raise AIUnavailable(sharing.refused_model(shared.owner, choice.model))
        guard = sharing.Guard(factory, shared, choice.model) if factory else None
        provider = sharing.SharedProvider(provider, conn, guard)
        if usage is not None:
            usage = replace(
                usage,
                user_id=shared.used_by_id,
                paid_by_id=shared.owner_id if shared.lent else None,
                price=price,
                context_kind=shared.context.kind if shared.context else None,
                context_id=shared.context.id if shared.context else None,
                contributor_id=shared.contributor_id,
            )
    return LabeledProvider(provider, f"{name} · {conn.model}", usage)


@dataclass(frozen=True)
class _Fallbacks:
    """IA de secours d'un compte : liste classée (de la plus forte à la plus faible) et
    droit de remonter dans la liste quand aucune IA plus bas ne répond."""

    ranking: list[_Choice]
    allow_up: bool


def _stored_ranking(session: Session, user: User) -> list[AIFallback]:
    stmt = (
        select(AIFallback)
        .where(AIFallback.user_id == user.id)
        .order_by(AIFallback.position, AIFallback.id)
    )
    return list(session.scalars(stmt))


def _ranking(session: Session, user: User, connections: dict[int, Connection]) -> list[_Choice]:
    """Liste classée du compte ; sans liste enregistrée, le modèle par défaut de chaque
    connexion complète, dans l'ordre des connexions. Une IA choisie pour un rôle sans être dans
    la liste (choix d'avant AIP-22) y figure en haut : les autres restent toutes ses secours."""
    out: list[_Choice] = []
    for row in _stored_ranking(session, user):
        choice = _Choice(row.connection_id, row.model)
        conn = connections.get(row.connection_id)
        if conn is not None and _allowed(conn, row.model) and choice not in out:
            out.append(choice)
    if not out:
        out = [
            _Choice(conn_id, conn.model)
            for conn_id, conn in connections.items()
            if conn.is_complete(user.is_admin)
        ]
    roles = _roles(session, user)
    held: list[_Choice] = []
    for name in ROLES:
        conn = connections.get(roles[name].connection_id) if name in roles else None
        if conn is None or not _allowed(conn, roles[name].model):
            continue
        choice = _Choice(roles[name].connection_id, roles[name].model or conn.model)
        if choice not in out and choice not in held:
            held.append(choice)
    return held + out


def _follow_model(session: Session, user: User, row: AIConnection, before: str) -> None:
    """Le modèle par défaut d'une connexion a changé (`before` → `row.model`) : la ligne de la
    liste suit, avec ses rôles, sauf si le nouveau modèle a déjà la sienne."""
    lines = {
        line.model: line for line in _stored_ranking(session, user) if line.connection_id == row.id
    }
    if before == row.model:
        return
    roles = [r for r in _role_rows(session, user).values() if r.connection_id == row.id]
    if row.model in lines:
        # Deux lignes distinctes : un rôle qui suivait le modèle par défaut reste sur la sienne.
        for role in roles:
            if role.model is None:
                role.model = before
        return
    if before in lines:
        lines[before].model = row.model
    for role in roles:
        if role.model == before:
            role.model = None


def _fallbacks(
    session: Session, user: User, connections: dict[int, Connection]
) -> _Fallbacks | None:
    stored = _read_user_settings(session, user)
    if not stored.fallback_enabled:
        return None
    return _Fallbacks(_ranking(session, user, connections), stored.fallback_up)


def _build_role(
    choice: _Choice,
    connections: dict[int, Connection],
    labels: dict[int, str],
    user: User,
    factory: Callable[[], Session] | None = None,
    fallbacks: _Fallbacks | None = None,
) -> LabeledProvider:
    """IA d'un rôle, avec ses IA de secours (construites seulement si besoin)."""
    primary = _build(choice, connections, labels, user, factory)
    if fallbacks is None:
        return primary
    order = fallback_order(fallbacks.ranking, choice, fallbacks.allow_up)
    backups = [
        (
            f"{_name(c.connection_id, connections, labels, user)} · {c.model}",
            partial(_build, c, connections, labels, user, factory),
        )
        for c in order
        if c.connection_id in connections
    ]
    return FallbackProvider(primary, backups) if backups else primary


def _build_roles(
    chosen: dict[str, _Choice],
    connections: dict[int, Connection],
    labels: dict[int, str],
    user: User,
    factory: Callable[[], Session] | None = None,
    fallbacks: _Fallbacks | None = None,
) -> tuple[dict[str, Provider], dict[str, str]]:
    """IA construites par rôle, et erreur des rôles inutilisables. Une IA secondaire
    inutilisable est ignorée : elle ne bloque pas l'IA principale (tuteur, publication…)."""
    built: dict[str, Provider] = {}
    errors: dict[str, str] = {}
    for role, choice in chosen.items():
        try:
            built[role] = _build_role(choice, connections, labels, user, factory, fallbacks)
        except AIError as exc:
            errors[role] = str(exc)
            logger.warning("IA « %s » inutilisable (compte %s) : %s", role, user.id, exc)
    return built, errors


def _ai_set(
    session: Session,
    settings: Settings,
    user: User,
    factory: Callable[[], Session] | None = None,
) -> AISet | None:
    connections = _connections(session, settings, user)
    return build_set(session, user, connections, _labels(session, user), factory)


def build_set(
    session: Session,
    user: User,
    connections: dict[int, Connection],
    labels: dict[int, str],
    factory: Callable[[], Session] | None = None,
) -> AISet | None:
    """IA par rôle d'un compte, selon ses réglages, limitées à ces connexions."""
    chosen = _resolve(_roles(session, user), connections, user.is_admin)
    if "main" not in chosen:
        return None
    stored = _read_user_settings(session, user)
    built, errors = _build_roles(
        chosen,
        connections,
        labels,
        user,
        factory,
        _fallbacks(session, user, connections),
    )
    if "main" in errors:
        raise AIError(errors["main"])
    return AISet(
        main=built["main"],
        light=built.get("light"),
        review=built.get("review"),
        light_levels=_levels(stored.light_min_level, stored.light_max_level),
        light_auto=stored.light_auto,
        review_auto=stored.review_auto,
        review_iterations=stored.review_iterations,
        review_scope=_choice(stored.review_scope, REVIEW_SCOPES, DEFAULT_REVIEW_SCOPE),
        generation_unit=_choice(stored.generation_unit, GENERATION_UNITS, DEFAULT_GENERATION_UNIT),
    )


def _choice(value: str | None, allowed: tuple[str, ...], default: str) -> str:
    """Valeur enregistrée ; une valeur inconnue (base modifiée à la main) vaut le défaut."""
    return value if value in allowed else default


def _levels(start: str | None, end: str | None) -> frozenset[str]:
    """Plage enregistrée ; une valeur inconnue (base modifiée à la main) vaut « débutant »."""
    return level_range(start if start in LEVELS else LEVELS[0], end if end in LEVELS else LEVELS[0])


NO_AI = "Aucun fournisseur d'IA configuré : ajoute-en un dans Réglages."


def _no_ai() -> HTTPException:
    return HTTPException(status_code=503, detail=NO_AI)


def _account_ai(
    user: UserDep, session: SessionDep, settings: SettingsDep, factory: FactoryDep
) -> AISet | None:
    """IA du compte par rôle (None : aucune connexion prête), qui enregistrent leur usage
    (page Coûts). Calculé une fois par requête : FastAPI garde le résultat d'une dépendance
    pour toute la requête."""
    try:
        return _ai_set(session, settings, user, factory)
    except AIError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


AccountAIDep = Annotated[AISet | None, Depends(_account_ai)]


class NoProvider:
    """Compte sans IA : tout appel échoue. Un co-auteur peut lancer une leçon sans avoir d'IA à
    lui, si un autre auteur prête la sienne ; les autres routes refusent (`require_provider`)."""

    name = "aucune"

    async def complete_json(self, system: str, prompt: str, schema: dict[str, Any]) -> Any:
        raise AIUnavailable(NO_AI)


def get_provider(ai: AccountAIDep) -> Provider:
    """IA principale du compte qui fait la requête, avec ses propres secrets (NoProvider s'il
    n'en a pas)."""
    return ai.main if ai is not None else NoProvider()


def require_provider(main: Annotated[Provider, Depends(get_provider)]) -> Provider:
    """IA principale du compte ; 503 s'il n'en a pas."""
    if isinstance(main, NoProvider):
        raise _no_ai()
    return main


def get_ai(ai: AccountAIDep, main: Annotated[Provider, Depends(get_provider)]) -> AISet:
    """Toutes les IA du compte par rôle. L'IA principale passe par get_provider (que les
    tests remplacent par un faux fournisseur)."""
    return replace(ai, main=main) if ai is not None else AISet(main=main)


def require_ai(ai: Annotated[AISet, Depends(get_ai)]) -> AISet:
    """Toutes les IA du compte ; 503 s'il n'a pas d'IA principale."""
    require_provider(ai.main)
    return ai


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
    # Modèles connus, proposés à la saisie.
    models: list[str]
    # Une connexion de ce type peut se partager avec un ami.
    shareable: bool


class ConnectionOut(BaseModel):
    id: int
    kind: str
    label: str
    model: str
    base_url: str | None
    secret_hint: str | None  # 4 derniers caractères, pour reconnaître la clé
    complete: bool
    # Réglages propres au type (session GPU : GPU choisi et durée).
    options: dict[str, Any] | None = None
    # Modèles à proposer à la saisie (seulement ceux qu'un ami permet, s'il la prête).
    models: list[str]
    # Pseudo de l'ami qui partage cette connexion ; None : connexion du compte.
    shared_by: str | None = None


class RoleOut(BaseModel):
    connection_id: int
    # Modèle choisi pour ce rôle ; None : modèle par défaut de la connexion.
    model: str | None


class FallbackOut(BaseModel):
    connection_id: int
    model: str
    # « Connexion · modèle ».
    label: str
    # Fournisseur (« Google Gemini », « Anthropic »…), affiché à côté du modèle.
    provider: str


class SettingsOut(BaseModel):
    kinds: list[KindOut]
    connections: list[ConnectionOut]
    # Choix enregistrés par rôle (main, light, review).
    roles: dict[str, RoleOut]
    # IA réellement utilisées : « Connexion · modèle » par rôle (absent : rôle inactif).
    active: dict[str, str]
    # Rôles choisis mais inutilisables, avec la cause (absents de `active`).
    errors: dict[str, str]
    light_min_level: str
    light_max_level: str
    light_auto: bool
    review_auto: bool
    review_iterations: int
    review_scope: str
    generation_unit: str
    # IA de secours classées (de la plus forte à la plus faible), essayées quand l'IA d'un
    # rôle échoue : d'abord plus bas dans la liste, puis plus haut si `fallback_up`.
    fallbacks: list[FallbackOut]
    # False : liste par défaut (modèle par défaut de chaque connexion), pas encore classée.
    fallback_custom: bool
    fallback_enabled: bool
    fallback_up: bool
    # IA par défaut des assistants (assistant, coach), prises dans `fallbacks`.
    uses: dict[str, RoleOut]
    can_store_keys: bool


class UsesIn(BaseModel):
    """IA par défaut des assistants ; None : l'IA principale. `coach` sert aussi aux cours
    « Révision d'examen »."""

    assistant: RoleIn | None = None
    coach: RoleIn | None = None


# Rôles et assistants (roles.ROLES et roles.USES).
RoleName = Literal["main", "light", "review", "assistant", "coach"]


class FallbackIn(RoleIn):
    # Rôles et assistants tenus par cette IA (main, light, review, assistant, coach).
    # None sur toutes les lignes : les rôles ne changent pas.
    roles: list[RoleName] | None = None


class FallbacksIn(BaseModel):
    """Liste classée des IA du compte, avec leurs rôles ; vide : retour à la liste par défaut."""

    entries: list[FallbackIn] = Field(default_factory=list, max_length=MAX_FALLBACKS)
    enabled: bool = True
    allow_up: bool = False


class OptionsIn(BaseModel):
    """Réglages de l'écriture et de la relecture, sans le choix des IA."""

    # Niveaux confiés d'office à l'IA économique : de `light_min_level` à `light_max_level`.
    light_min_level: LevelName = "debutant"
    light_max_level: LevelName = "debutant"
    # L'IA principale peut confier à l'IA économique d'autres modules simples (jamais expert).
    light_auto: bool = True
    review_auto: bool = True
    # Tours « relecture → corrections par l'IA qui a écrit » ; 0 : relecture seule.
    review_iterations: int = Field(default=1, ge=0, le=MAX_REVIEW_ITERATIONS)
    # Ce que la revue lit d'un coup (et attend d'avoir en entier) : niveau par défaut.
    review_scope: ReviewScope = "niveau"
    # Ce qu'une demande d'écriture génère : la leçon seule par défaut.
    generation_unit: GenerationUnit = "lecon"

    @model_validator(mode="after")
    def _check_range(self) -> Self:
        check_levels(self.light_min_level, self.light_max_level)
        return self


class RolesIn(OptionsIn):
    """Choix des IA par rôle ; un rôle absent ou None n'est pas utilisé."""

    main: RoleIn | None = None
    light: RoleIn | None = None
    review: RoleIn | None = None


class ConnectionIn(BaseModel):
    """Connexion à modifier. secret absent : inchangé ; chaîne vide : supprimé."""

    label: str = Field(default="", max_length=100)
    model: str = Field(min_length=1, max_length=200, pattern=r"^\S+$")
    base_url: str | None = Field(default=None, max_length=500)
    secret: str | None = Field(default=None, max_length=4000, pattern=r"^\S*$")
    # Session GPU (ovh_gpu) : {"flavor": "auto" | nom OVH, "hours": n}.
    options: dict[str, Any] | None = None


class ConnectionCreate(ConnectionIn):
    kind: str


class ModelPriceOut(BaseModel):
    input_per_mtok: float
    output_per_mtok: float


class ModelsOut(BaseModel):
    # Modèles donnés par le fournisseur (vide si la liste n'a pas pu être lue).
    models: list[str]
    # Pourquoi la liste du fournisseur manque (les modèles connus restent proposés).
    error: str | None
    # Tarif de ces modèles, des modèles connus et de celui de la connexion, quand on le connaît.
    prices: dict[str, ModelPriceOut] = {}


class TestOut(BaseModel):
    ok: bool
    message: str


def _kind_out(kind: Kind) -> KindOut:
    values = {f: getattr(kind, f) for f in KindOut.model_fields if f != "shareable"}
    return KindOut(**{**values, "models": known_models(kind), "shareable": kind.name in SHAREABLE})


def _out(session: Session, settings: Settings, user: User) -> SettingsOut:
    connections = _connections(session, settings, user)
    labels = _labels(session, user)
    rows = {row.id: row for row in _rows(session, user)}
    roles = _roles(session, user)
    stored = _read_user_settings(session, user)
    chosen = _resolve(roles, connections, user.is_admin)
    _, errors = _build_roles(chosen, connections, labels, user)
    kinds = {k.name: k for k in kinds_for(user.is_admin)}
    return SettingsOut(
        kinds=[_kind_out(k) for k in kinds.values()],
        connections=[
            ConnectionOut(
                id=conn_id,
                kind=c.kind,
                label=labels.get(conn_id, ""),
                # Session GPU : le dépôt choisi (pas le nom servi par la session en cours).
                model=rows[conn_id].model if c.kind == "ovh_gpu" and conn_id in rows else c.model,
                # Connexion partagée : ni l'adresse ni la fin de la clé ne sortent.
                base_url=c.base_url if c.shared is None else None,
                secret_hint=(
                    c.secret[-4:] if c.secret and c.shared is None and c.kind != "ovh_gpu" else None
                ),
                complete=c.is_complete(user.is_admin),
                options=rows[conn_id].options if conn_id in rows else None,
                models=_offered(c, user),
                shared_by=c.shared.owner if c.shared is not None else None,
            )
            for conn_id, c in connections.items()
        ],
        roles={
            name: RoleOut(connection_id=row.connection_id, model=row.model)
            for name, row in roles.items()
            if row.connection_id in connections
        },
        active={
            role: f"{labels.get(c.connection_id) or kinds[connections[c.connection_id].kind].label}"
            f" · {c.model}"
            for role, c in chosen.items()
            if role not in errors
        },
        errors=errors,
        light_min_level=stored.light_min_level,
        light_max_level=stored.light_max_level,
        light_auto=stored.light_auto,
        review_auto=stored.review_auto,
        review_iterations=stored.review_iterations,
        review_scope=_choice(stored.review_scope, REVIEW_SCOPES, DEFAULT_REVIEW_SCOPE),
        generation_unit=_choice(stored.generation_unit, GENERATION_UNITS, DEFAULT_GENERATION_UNIT),
        fallbacks=[
            FallbackOut(
                connection_id=c.connection_id,
                model=c.model,
                label=f"{_name(c.connection_id, connections, labels, user)} · {c.model}",
                provider=_provider_name(connections[c.connection_id], user),
            )
            for c in _ranking(session, user, connections)
        ],
        fallback_custom=any(
            row.connection_id in connections for row in _stored_ranking(session, user)
        ),
        fallback_enabled=stored.fallback_enabled,
        fallback_up=stored.fallback_up,
        uses={
            name: RoleOut(
                connection_id=row.connection_id,
                model=row.model or connections[row.connection_id].model,
            )
            for name, row in _uses(session, user).items()
            if row.connection_id in connections
        },
        can_store_keys=bool(settings.secret_key),
    )


def _offered(conn: Connection, user: User) -> list[str]:
    kind = get_kind(conn.kind, user.is_admin)
    known = known_models(kind) if kind else []
    return conn.shared.rule.offered(known) if conn.shared is not None else known


def _provider_name(conn: Connection, user: User) -> str:
    kind = get_kind(conn.kind, user.is_admin)
    return kind.label if kind else conn.kind


def _pick(
    session: Session, user: User, connections: dict[int, Connection], choice: RoleIn
) -> _Choice:
    """IA choisie pour un assistant : une des IA de secours du compte (422 sinon)."""
    conn = connections.get(choice.connection_id)
    if conn is None:
        raise HTTPException(status_code=422, detail="Configure d'abord cette connexion.")
    pick = _Choice(choice.connection_id, choice.model or conn.model)
    if pick not in _ranking(session, user, connections):
        raise HTTPException(status_code=422, detail="Choisis une IA de ta liste (Réglages).")
    return pick


def check_use_choice(choice: RoleIn, session: Session, settings: Settings, user: User) -> RoleIn:
    """Vérifie une IA choisie dans une discussion ; renvoie le choix complet (modèle)."""
    pick = _pick(session, user, _connections(session, settings, user), choice)
    return RoleIn(connection_id=pick.connection_id, model=pick.model)


def _gpu_stopped(session: Session, connection_id: int, conn: Connection) -> bool:
    """Connexion GPU sans session en démarrage ni en marche."""
    if conn.kind != "ovh_gpu" or conn.base_url:
        return False
    from app.cloud import service as cloud

    return not cloud.gpu_session_up(session, connection_id)


def use_provider(
    main: Provider,
    uses: tuple[str, ...],
    override: RoleIn | None,
    session: Session,
    settings: Settings,
    user: User,
    factory: Callable[[], Session] | None = None,
) -> Provider:
    """IA d'un assistant : celle choisie dans la discussion, sinon la première IA par défaut
    réglée parmi `uses`, sinon l'IA principale (`main`, de get_provider). Une IA devenue
    inutilisable (connexion supprimée ou incomplète, retirée de la liste) est sautée, comme
    une IA par défaut sur une session GPU arrêtée (GPU-03) : seul un choix fait dans la
    discussion attend la session ou échoue."""
    stored = _uses(session, user)
    wanted: list[RoleIn] = [override] if override is not None else []
    wanted += [
        RoleIn(connection_id=stored[name].connection_id, model=stored[name].model)
        for name in uses
        if name in stored
    ]
    if not wanted:
        return main
    connections = _connections(session, settings, user)
    ranking = _ranking(session, user, connections)
    for index, choice in enumerate(wanted):
        conn = connections.get(choice.connection_id)
        if conn is None or not conn.is_complete(user.is_admin):
            continue
        pick = _Choice(choice.connection_id, choice.model or conn.model)
        if pick not in ranking:
            continue
        explicit = override is not None and index == 0  # choisie dans la discussion
        if not explicit and _gpu_stopped(session, choice.connection_id, conn):
            continue
        try:
            return _build_role(
                pick,
                connections,
                _labels(session, user),
                user,
                factory,
                _fallbacks(session, user, connections),
            )
        except AIError as exc:
            logger.warning("IA d'assistant inutilisable (compte %s) : %s", user.id, exc)
    return main


def _kind_or_404(name: str, user: User) -> Kind:
    kind = get_kind(name, user.is_admin)
    if kind is None:
        raise HTTPException(status_code=404, detail=f"Fournisseur inconnu : {name}")
    return kind


def _row_or_404(session: Session, user: User, connection_id: int) -> AIConnection:
    row = session.get(AIConnection, connection_id)
    if row is None or row.user_id != user.id or get_kind(row.kind, user.is_admin) is None:
        raise HTTPException(status_code=404, detail="Connexion introuvable")
    return row


def check_course_options(
    options: CourseAIOptions, session: Session, settings: Settings, user: User
) -> dict[str, object]:
    """Vérifie que les connexions choisies pour un cours sont celles du compte ; renvoie les
    options à garder avec le cours (sans les champs absents)."""
    connections = _connections(session, settings, user)
    for name in ROLES:
        choice: RoleIn | None = getattr(options, name)
        if choice is not None and choice.connection_id not in connections:
            raise HTTPException(status_code=422, detail="Configure d'abord cette connexion.")
        if choice is not None:
            _check_model(connections[choice.connection_id], choice.model)
    return options.model_dump(exclude_none=True)


def course_ai(
    ai: AISet,
    stored: dict[str, object] | None,
    session: Session,
    settings: Settings,
    user: User,
    factory: Callable[[], Session] | None = None,
) -> AISet:
    """IA d'un cours : celles du compte, remplacées par les paramètres avancés du cours.
    Une connexion supprimée depuis la création du cours : on reprend l'IA du compte."""
    if not stored:
        return ai
    try:
        options = CourseAIOptions.model_validate(stored)
    except ValueError:
        logger.warning("Paramètres IA illisibles pour un cours du compte %s", user.id)
        return ai
    built: dict[str, Provider] = {}
    if any(getattr(options, name) is not None for name in ROLES):
        connections = _connections(session, settings, user)
        labels = _labels(session, user)
        fallbacks = _fallbacks(session, user, connections)
        for name in ROLES:
            choice: RoleIn | None = getattr(options, name)
            conn = connections.get(choice.connection_id) if choice is not None else None
            if choice is None or conn is None or not conn.is_complete(user.is_admin):
                continue
            pick = _Choice(choice.connection_id, choice.model or conn.model)
            try:
                built[name] = _build_role(pick, connections, labels, user, factory, fallbacks)
            except AIError as exc:
                if name == "main":
                    raise
                logger.warning(
                    "IA « %s » du cours inutilisable (compte %s) : %s", name, user.id, exc
                )
    light = built.get("light", ai.light)
    review = built.get("review", ai.review)
    if options.use_light is False:
        light = None
    if options.use_review is False:
        review = None
    levels = ai.light_levels
    if options.light_min_level is not None or options.light_max_level is not None:
        current = sorted(levels, key=LEVELS.index)
        start = options.light_min_level or (current[0] if current else LEVELS[0])
        end = options.light_max_level or (current[-1] if current else start)
        levels = level_range(start, end) if LEVELS.index(end) >= LEVELS.index(start) else levels
    return AISet(
        main=built.get("main", ai.main),
        light=light,
        review=review,
        light_levels=levels,
        light_auto=ai.light_auto if options.light_auto is None else options.light_auto,
        review_auto=ai.review_auto if options.review_auto is None else options.review_auto,
        review_iterations=(
            ai.review_iterations if options.review_iterations is None else options.review_iterations
        ),
        review_scope=options.review_scope or ai.review_scope,
        generation_unit=options.generation_unit or ai.generation_unit,
    )


@router.get("", response_model=SettingsOut)
def read_settings(user: UserDep, session: SessionDep, settings: SettingsDep) -> SettingsOut:
    return _out(session, settings, user)


@router.put("/roles", response_model=SettingsOut)
def update_roles(
    body: RolesIn, user: UserDep, session: SessionDep, settings: SettingsDep
) -> SettingsOut:
    connections = _connections(session, settings, user)
    current = _roles(session, user)
    for name in ROLES:
        choice: RoleIn | None = getattr(body, name)
        row = current.get(name)
        if choice is None:
            if row is not None:
                session.delete(row)
            continue
        if choice.connection_id not in connections:
            raise HTTPException(status_code=422, detail="Configure d'abord cette connexion.")
        # Un choix interdit depuis n'empêche pas d'enregistrer le reste.
        if row is None or (row.connection_id, row.model) != (
            choice.connection_id,
            choice.model or None,
        ):
            _check_model(connections[choice.connection_id], choice.model)
        if row is None:
            row = AIRole(user_id=user.id, role=name)
            session.add(row)
        row.connection_id = choice.connection_id
        row.model = choice.model or None
    _save_options(session, user, body)
    session.commit()
    return _out(session, settings, user)


@router.put("/options", response_model=SettingsOut)
def update_options(
    body: OptionsIn, user: UserDep, session: SessionDep, settings: SettingsDep
) -> SettingsOut:
    """Enregistre les réglages de l'écriture et de la relecture (les IA se choisissent dans la
    liste, voir update_fallbacks)."""
    _save_options(session, user, body)
    session.commit()
    return _out(session, settings, user)


def _save_options(session: Session, user: User, body: OptionsIn) -> None:
    stored = _user_settings(session, user)
    stored.light_min_level = body.light_min_level
    stored.light_max_level = body.light_max_level
    stored.light_auto = body.light_auto
    stored.review_auto = body.review_auto
    stored.review_iterations = body.review_iterations
    stored.review_scope = body.review_scope
    stored.generation_unit = body.generation_unit


@router.put("/uses", response_model=SettingsOut)
def update_uses(
    body: UsesIn, user: UserDep, session: SessionDep, settings: SettingsDep
) -> SettingsOut:
    """Enregistre l'IA par défaut de chaque assistant, prise dans la liste des IA de
    secours."""
    connections = _connections(session, settings, user)
    current = _uses(session, user)
    for name in USES:
        choice: RoleIn | None = getattr(body, name)
        row = current.get(name)
        if choice is None:
            if row is not None:
                session.delete(row)
            continue
        pick = _pick(session, user, connections, choice)
        if row is None:
            row = AIRole(user_id=user.id, role=name)
            session.add(row)
        row.connection_id = pick.connection_id
        row.model = pick.model
    session.commit()
    return _out(session, settings, user)


@router.put("/fallbacks", response_model=SettingsOut)
def update_fallbacks(
    body: FallbacksIn, user: UserDep, session: SessionDep, settings: SettingsDep
) -> SettingsOut:
    """Enregistre la liste classée des IA (doublons retirés) et, si les lignes les donnent, les
    rôles de chacune."""
    connections = _connections(session, settings, user)
    before = _ranking(session, user, connections)
    entries: list[_Choice] = []
    held: dict[str, _Choice] = {}
    for entry in body.entries:
        conn = connections.get(entry.connection_id)
        if conn is None:
            raise HTTPException(status_code=422, detail="Configure d'abord cette connexion.")
        _check_model(conn, entry.model)
        choice = _Choice(entry.connection_id, entry.model or conn.model)
        if choice not in entries:
            entries.append(choice)
        for name in entry.roles or []:
            if name in held and held[name] != choice:
                raise HTTPException(status_code=422, detail="Un rôle ne va qu'à une seule IA.")
            held[name] = choice
    if any(entry.roles is not None for entry in body.entries):
        _save_held(session, user, connections, held, before)
    for row in _stored_ranking(session, user):
        session.delete(row)
    session.flush()
    for position, choice in enumerate(entries):
        session.add(
            AIFallback(
                user_id=user.id,
                position=position,
                connection_id=choice.connection_id,
                model=choice.model,
            )
        )
    stored = _user_settings(session, user)
    stored.fallback_enabled = body.enabled
    stored.fallback_up = body.allow_up
    session.commit()
    return _out(session, settings, user)


def _save_held(
    session: Session,
    user: User,
    connections: dict[int, Connection],
    held: dict[str, _Choice],
    before: list[_Choice],
) -> None:
    """Donne les rôles aux IA de la liste ; un rôle que plus personne ne tient est libéré."""
    current = _role_rows(session, user)
    for name in (*ROLES, *USES):
        choice, row = held.get(name), current.get(name)
        if choice is None:
            # Une IA que la liste ne montrait pas (modèle retiré par l'ami qui la prête) garde
            # son rôle : le compte n'a pas pu choisir de le lui enlever.
            conn = connections.get(row.connection_id) if row is not None else None
            if row is not None and (
                conn is None or _Choice(row.connection_id, row.model or conn.model) in before
            ):
                session.delete(row)
            continue
        if row is None:
            row = AIRole(user_id=user.id, role=name)
            session.add(row)
        row.connection_id = choice.connection_id
        # Modèle par défaut de la connexion : le rôle le suivra s'il change.
        default = connections[choice.connection_id].model
        row.model = None if choice.model == default else choice.model


def _apply(
    row: AIConnection, kind: Kind, body: ConnectionIn, user: User, settings: Settings
) -> None:
    base_url = None
    if kind.url_label:
        if not body.base_url:
            raise HTTPException(status_code=422, detail="Adresse obligatoire.")
        try:
            base_url = check_url_format(body.base_url, public_only=not user.is_admin)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
    row.label = body.label.strip()
    row.model = body.model
    row.base_url = base_url
    if kind.name == "ovh_gpu":
        row.options = _gpu_options(body, settings)
        return  # pas de secret : la clé est créée pour chaque session
    if body.secret == "":
        if kind.secret == "required":
            raise HTTPException(status_code=422, detail=f"{kind.secret_label} obligatoire.")
        row.secret = None
    elif body.secret is not None:
        try:
            row.secret = crypto.encrypt(settings.secret_key, body.secret)
        except crypto.KeyStoreError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc


def _gpu_options(body: ConnectionIn, settings: Settings) -> dict[str, Any]:
    from app.cloud import catalog

    if not catalog.HF_REPO.match(body.model):
        raise HTTPException(
            status_code=422, detail="Modèle attendu sous la forme « organisation/nom »."
        )
    raw = body.options or {}
    flavor = raw.get("flavor", "auto")
    if flavor != "auto" and flavor not in catalog.FLAVOR_NAMES:
        raise HTTPException(status_code=422, detail="GPU inconnu.")
    hours = raw.get("hours", 1)
    if not isinstance(hours, int) or not 1 <= hours <= settings.gpu_max_hours:
        raise HTTPException(
            status_code=422, detail=f"Durée entre 1 et {settings.gpu_max_hours} heures."
        )
    return {"flavor": flavor, "hours": hours}


@router.post("/connections", response_model=SettingsOut, status_code=201)
def create_connection(
    body: ConnectionCreate, user: UserDep, session: SessionDep, settings: SettingsDep
) -> SettingsOut:
    kind = _kind_or_404(body.kind, user)
    if kind.secret == "required" and not body.secret:
        raise HTTPException(status_code=422, detail=f"{kind.secret_label} obligatoire.")
    if len(_rows(session, user)) >= MAX_CONNECTIONS:
        raise HTTPException(
            status_code=422, detail=f"{MAX_CONNECTIONS} connexions au plus par compte."
        )
    row = AIConnection(user_id=user.id, kind=kind.name)
    _apply(row, kind, body, user, settings)
    session.add(row)
    ranking = _stored_ranking(session, user)
    if ranking and len(ranking) < MAX_FALLBACKS:
        # Liste déjà classée : la nouvelle connexion (son modèle par défaut) va en bas.
        session.flush()
        position = max(r.position for r in ranking) + 1
        session.add(
            AIFallback(user_id=user.id, position=position, connection_id=row.id, model=row.model)
        )
    session.commit()
    return _out(session, settings, user)


@router.put("/connections/{connection_id}", response_model=SettingsOut)
def save_connection(
    connection_id: int,
    body: ConnectionIn,
    user: UserDep,
    session: SessionDep,
    settings: SettingsDep,
) -> SettingsOut:
    row = _row_or_404(session, user, connection_id)
    before = row.model
    _apply(row, _kind_or_404(row.kind, user), body, user, settings)
    _follow_model(session, user, row, before)
    session.commit()
    return _out(session, settings, user)


@router.delete("/connections/{connection_id}", response_model=SettingsOut)
def delete_connection(
    connection_id: int, user: UserDep, session: SessionDep, settings: SettingsDep
) -> SettingsOut:
    row = _row_or_404(session, user, connection_id)
    # Les rôles et IA de secours qui visaient cette connexion disparaissent avec elle.
    for role in _role_rows(session, user).values():
        if role.connection_id == row.id:
            session.delete(role)
    for fallback in _stored_ranking(session, user):
        if fallback.connection_id == row.id:
            session.delete(fallback)
    session.flush()  # rôles d'abord : l'ordre des DELETE n'est pas garanti sinon
    session.delete(row)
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


@router.post("/connections/{connection_id}/test", response_model=TestOut)
async def test_connection(
    connection_id: int,
    user: UserDep,
    session: SessionDep,
    settings: SettingsDep,
    factory: FactoryDep,
    model: str | None = None,
) -> TestOut:
    """Petite requête réelle au fournisseur, pour vérifier secret, adresse et modèle (celui de
    la connexion, ou `model` pour tester un autre modèle avec la même clé). Une IA prêtée se
    teste aussi : l'essai compte dans la limite du prêt."""
    connections = _connections(session, settings, user)
    conn = connections.get(connection_id)
    if conn is None:
        # Aussi une connexion devenue interdite à ce compte : le test dit pourquoi.
        conn = connections[connection_id] = _connection(
            settings, _row_or_404(session, user, connection_id)
        )
    if model:
        if not re.fullmatch(r"\S{1,200}", model):
            raise HTTPException(status_code=422, detail="Nom de modèle invalide.")
        conn = replace(conn, model=model)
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
        provider: Provider
        if conn.shared is None:
            provider = build_provider(conn, user.is_admin)
        else:
            # Même chemin qu'un vrai usage : modèles permis, limite, tarif connu, dépense notée.
            choice = _Choice(connection_id, conn.model)
            provider = _build(choice, connections, _labels(session, user), user, factory)
        with meter.context(purpose="connection_test"):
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


# Liste des modèles : lue toute seule par les champs « modèle », donc gardée quelques heures ;
# `refresh` la redemande. L'appel réel au fournisseur est limité, par compte et connexion.
MODELS_INTERVAL = 3.0
MODELS_TTL = 6 * 3600.0
# Échec gardé moins longtemps : assez pour ne pas rappeler un service en panne à chaque champ.
MODELS_ERROR_TTL = 300.0
MAX_CACHED_MODELS = 500
_last_models: dict[tuple[int, int], float] = {}


@dataclass(frozen=True)
class _CachedModels:
    # Connexion telle qu'elle était : une clé ou une adresse changée relance la lecture.
    source: tuple[str, str | None, str | None]
    until: float
    result: ModelsOut


# Par compte et connexion : l'erreur montrée au propriétaire peut citer l'adresse du service,
# que l'invité ne doit pas voir.
_models_cache: dict[tuple[int, int], _CachedModels] = {}


def _models_out(session: Session, user: User, conn: Connection, result: ModelsOut) -> ModelsOut:
    """Réponse à partir de la liste en cache : modèles permis seulement pour une IA prêtée, et
    prix. Calculée à chaque fois : une règle ou un tarif changé vaut tout de suite."""
    models = result.models
    if conn.shared is not None:
        models = conn.shared.rule.keep(models)
    # Au tarif de celui qui paie.
    custom = conn.shared.prices if conn.shared is not None else custom_prices(session, user.id)
    free = Price(0, 0) if conn.kind in FREE_KINDS else None
    prices = {}
    for name in dict.fromkeys([*models, *_offered(conn, user), conn.model]):
        price = free or find_price(name, custom)
        if name and price is not None:
            prices[name] = ModelPriceOut(
                input_per_mtok=price.input_per_mtok, output_per_mtok=price.output_per_mtok
            )
    return ModelsOut(models=models, error=result.error, prices=prices)


@router.get("/connections/{connection_id}/models", response_model=ModelsOut)
async def connection_models(
    connection_id: int,
    user: UserDep,
    session: SessionDep,
    settings: SettingsDep,
    refresh: bool = False,
) -> ModelsOut:
    """Modèles que le fournisseur propose pour cette connexion (sa clé, son adresse), aussi
    pour une connexion partagée (demander la liste ne coûte rien)."""
    conn = _connections(session, settings, user).get(connection_id)
    if conn is None:
        raise HTTPException(status_code=404, detail="Connexion introuvable")
    now = time.monotonic()
    source = (conn.kind, conn.base_url, conn.secret)
    key = (user.id, connection_id)
    cached = _models_cache.get(key)
    if cached and not refresh and cached.source == source and now < cached.until:
        return _models_out(session, user, conn, cached.result)
    if now - _last_models.get(key, -MODELS_INTERVAL) < MODELS_INTERVAL:
        raise HTTPException(
            status_code=429, detail="Patiente quelques secondes avant de redemander la liste."
        )
    for old in [k for k, t in _last_models.items() if now - t >= MODELS_INTERVAL]:
        del _last_models[old]
    _last_models[key] = now
    try:
        models = await asyncio.wait_for(list_models(conn, user.is_admin), TEST_TIMEOUT)
        result = ModelsOut(models=models, error=None)
    except AIError as exc:
        hidden = conn.shared is not None and conn.kind == "openai_compatible"
        # L'erreur peut citer l'adresse du service, que l'invité n'a pas à connaître.
        result = ModelsOut(models=[], error="Service injoignable." if hidden else str(exc))
    except TimeoutError:
        result = ModelsOut(models=[], error=f"Pas de réponse en {TEST_TIMEOUT:.0f} s.")
    _models_cache.pop(key, None)
    while len(_models_cache) >= MAX_CACHED_MODELS:
        del _models_cache[next(iter(_models_cache))]  # la plus ancienne
    _models_cache[key] = _CachedModels(
        source, now + (MODELS_ERROR_TTL if result.error else MODELS_TTL), result
    )
    return _models_out(session, user, conn, result)
