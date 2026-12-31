"""Partage d'une connexion d'IA avec un autre compte (AIP-19), avec une limite par mois.

Le propriétaire invite un compte par son pseudo ; une fois l'invitation acceptée, la connexion
apparaît parmi celles de l'invité, sous le même identifiant. L'invité ne voit ni la clé ni
l'adresse. Chaque appel vérifie d'abord en base que le partage tient encore (pas arrêté, pas en
pause, limite pas atteinte) : une génération longue s'arrête donc aussi.

Partageables : les fournisseurs à clé API facturés à l'usage (registry.SHAREABLE). Jamais
l'abonnement Claude, réservé à son titulaire par les conditions d'Anthropic.

La limite porte sur les dollars dépensés depuis le 1er du mois (UTC), au tarif du PROPRIÉTAIRE
(ses tarifs saisis, sinon les tarifs intégrés), jamais à celui de l'invité.
"""

import json
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlsplit

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.ai.base import AIError, AIUnavailable, Image, Provider, sees_images
from app.ai.model_rule import Mode, ModelRule
from app.ai.registry import SHAREABLE, AIContext, Connection, SharedBy, get_kind, known_models
from app.auth.service import username_key
from app.models import AIConnection, AIFallback, AIGrant, AIRole, AIShare, AIUsage, User
from app.usage import meter
from app.usage.service import custom_prices

# Comptes avec qui partager une même connexion.
MAX_SHARES = 20
# Jetons estimés d'après la longueur du texte quand le fournisseur ne les donne pas (large :
# environ 4 caractères par jeton en réalité), pour que la limite tienne quand même.
CHARS_PER_TOKEN = 3


class ShareError(Exception):
    """Partage refusé ; `status` : code HTTP."""

    def __init__(self, message: str, status: int = 422) -> None:
        super().__init__(message)
        self.status = status


def month_start(now: datetime | None = None) -> datetime:
    return (now or datetime.now(UTC)).replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def spent(session: Session, owner_id: int, share: AIShare) -> float:
    """Dollars dépensés ce mois-ci par l'invité avec cette connexion. Compté par compte et
    connexion : arrêter puis refaire un partage ne remet pas le compteur à zéro."""
    total = session.scalar(
        select(func.coalesce(func.sum(AIUsage.cost_usd), 0.0)).where(
            AIUsage.paid_by_id == owner_id,
            AIUsage.user_id == share.user_id,
            AIUsage.connection_id == share.connection_id,
            # Pas les tours du propriétaire dans un contenu à plusieurs : son IA, pas le prêt.
            func.coalesce(AIUsage.contributor_id, share.user_id) == share.user_id,
            AIUsage.created_at >= month_start(),
        )
    )
    return float(total or 0.0)


Row = tuple[AIShare, AIConnection, User]


def received(session: Session, user_id: int) -> list[Row]:
    """Partages reçus (en attente compris) : partage, connexion, propriétaire."""
    rows = session.execute(
        select(AIShare, AIConnection, User)
        .join(AIConnection, AIConnection.id == AIShare.connection_id)
        .join(User, User.id == AIConnection.user_id)
        .where(AIShare.user_id == user_id, AIConnection.kind.in_(SHAREABLE))
        .order_by(AIShare.id)
    )
    return [(share, conn, owner) for share, conn, owner in rows]


def given(session: Session, user_id: int) -> list[Row]:
    """Partages faits : partage, connexion, invité."""
    rows = session.execute(
        select(AIShare, AIConnection, User)
        .join(AIConnection, AIConnection.id == AIShare.connection_id)
        .join(User, User.id == AIShare.user_id)
        .where(AIConnection.user_id == user_id)
        .order_by(AIShare.id)
    )
    return [(share, conn, friend) for share, conn, friend in rows]


def rule_of(share: AIShare) -> ModelRule:
    if share.models_mode not in ("only", "except"):
        return ModelRule()
    mode: Mode = "only" if share.models_mode == "only" else "except"
    return ModelRule(mode, tuple(share.models))


def _set_rule(share: AIShare, rule: ModelRule) -> None:
    """Enregistre les modèles permis, sans doublon."""
    names = list(dict.fromkeys(rule.names)) if rule.mode != "all" else []
    if rule.mode != "all" and not names:
        raise ShareError("Choisis au moins un modèle, ou permets tous les modèles.")
    share.models_mode = rule.mode
    share.models = names


def lent_model(share: AIShare, conn: AIConnection) -> str:
    """Modèle par défaut de la connexion, tel que l'invité le voit."""
    kind = get_kind(conn.kind, is_admin=False)
    return rule_of(share).default(conn.model, known_models(kind) if kind else ())


def shared_by(session: Session, share: AIShare, owner: User) -> SharedBy:
    return SharedBy(
        owner_id=owner.id,
        owner=owner.username or "un ami",
        owner_is_admin=owner.is_admin,
        used_by_id=share.user_id,
        prices=custom_prices(session, owner.id),
        share_id=share.id,
        paused=share.paused,
        rule=rule_of(share),
    )


def create(
    session: Session,
    owner: User,
    connection_id: int,
    username: str,
    limit_usd: float,
    rule: ModelRule = ModelRule(),  # noqa: B008  (immuable)
) -> AIShare:
    conn = session.get(AIConnection, connection_id)
    if conn is None or conn.user_id != owner.id:
        raise ShareError("Connexion introuvable", 404)
    if conn.kind not in SHAREABLE:
        raise ShareError(
            "Cette connexion ne se partage pas : seulement une clé API payée à l'usage."
        )
    if not owner.username:
        raise ShareError("Choisis d'abord ton pseudo : ton ami doit savoir qui l'invite.", 409)
    friend = session.scalar(select(User).where(User.username_key == username_key(username)))
    if friend is None:
        raise ShareError("Aucun compte n'a ce pseudo.", 404)
    if friend.id == owner.id:
        raise ShareError("C'est ton propre pseudo.")
    shares = list(session.scalars(select(AIShare).where(AIShare.connection_id == conn.id)))
    if any(s.user_id == friend.id for s in shares):
        raise ShareError(f"Tu partages déjà cette connexion avec {friend.username}.", 409)
    if len(shares) >= MAX_SHARES:
        raise ShareError(f"{MAX_SHARES} amis au plus par connexion.")
    share = AIShare(connection_id=conn.id, user_id=friend.id, limit_usd=limit_usd)
    _set_rule(share, rule)
    session.add(share)
    try:
        session.commit()
    except IntegrityError as exc:  # deux clics au même moment
        session.rollback()
        raise ShareError("Tu partages déjà cette connexion avec ce compte.", 409) from exc
    return share


def _owned(session: Session, user: User, share_id: int) -> AIShare:
    share = session.get(AIShare, share_id)
    conn = session.get(AIConnection, share.connection_id) if share is not None else None
    if share is None or conn is None or conn.user_id != user.id:
        raise ShareError("Partage introuvable", 404)
    return share


def change(
    session: Session,
    owner: User,
    share_id: int,
    limit_usd: float,
    paused: bool,
    rule: ModelRule | None = None,
) -> None:
    """`rule` None : modèles permis inchangés."""
    share = _owned(session, owner, share_id)
    if rule is not None:
        _set_rule(share, rule)
    share.limit_usd = limit_usd
    share.paused = paused
    session.commit()


def accept(session: Session, user: User, share_id: int) -> None:
    share = session.get(AIShare, share_id)
    if share is None or share.user_id != user.id:
        raise ShareError("Partage introuvable", 404)
    if share.accepted_at is not None:
        return
    share.accepted_at = datetime.now(UTC)
    # Liste de secours déjà classée : la connexion partagée va en bas, comme une nouvelle.
    last = session.scalar(
        select(func.max(AIFallback.position)).where(AIFallback.user_id == user.id)
    )
    conn = session.get(AIConnection, share.connection_id)
    model = lent_model(share, conn) if conn is not None else ""
    if last is not None and conn is not None and model:
        session.add(
            AIFallback(user_id=user.id, position=last + 1, connection_id=conn.id, model=model)
        )
    session.commit()


def stop(session: Session, user: User, share_id: int) -> None:
    """Fin du partage : par le propriétaire, ou par l'invité (refus ou départ)."""
    share = session.get(AIShare, share_id)
    if share is None or share.user_id != user.id:
        share = _owned(session, user, share_id)
    for model in (AIRole, AIFallback):
        rows = session.scalars(
            select(model).where(
                model.user_id == share.user_id, model.connection_id == share.connection_id
            )
        )
        for row in rows:
            session.delete(row)
    session.delete(share)
    session.commit()


def context_spent(session: Session, context: AIContext, owner_id: int) -> float:
    """Dollars dépensés pendant les tours de ce compte dans un contenu à plusieurs, depuis le
    début, avec ses IA ou celles qu'un ami lui prête."""
    total = session.scalar(
        select(func.coalesce(func.sum(AIUsage.cost_usd), 0.0)).where(
            func.coalesce(AIUsage.contributor_id, AIUsage.paid_by_id, AIUsage.user_id) == owner_id,
            AIUsage.context_kind == context.kind,
            AIUsage.context_id == context.id,
        )
    )
    return float(total or 0.0)


def find_grant(session: Session, context: AIContext, user_id: int) -> AIGrant | None:
    return session.scalar(
        select(AIGrant).where(
            AIGrant.context_kind == context.kind,
            AIGrant.context_id == context.id,
            AIGrant.user_id == user_id,
        )
    )


def grant_left(session: Session, context: AIContext, grant: AIGrant) -> bool:
    """Reste-t-il quelque chose de la limite de cet accord (toujours vrai sans limite) ?"""
    if grant.limit_usd is None:
        return True
    return context_spent(session, context, grant.user_id) < grant.limit_usd


def refused_model(owner: str, model: str) -> str:
    return f"{owner} ne te permet pas le modèle {model} : choisis-en un autre."


def loan_problem(session: Session, shared: SharedBy, model: str | None = None) -> str | None:
    """Pourquoi ce prêt d'un ami (ou ce modèle, si donné) ne peut pas servir en ce moment ; None
    s'il le peut."""
    owner = shared.owner
    share = session.get(AIShare, shared.share_id)
    if share is None or share.accepted_at is None:
        return f"{owner} ne partage plus cette IA avec toi."
    if share.paused:
        return f"{owner} a mis en pause le partage de cette IA."
    if model is not None and not rule_of(share).allows(model):
        return refused_model(owner, model)
    if spent(session, shared.owner_id, share) >= share.limit_usd:
        return (
            f"Limite du mois atteinte pour l'IA partagée par {owner}. Elle repart le 1er "
            "du mois ; d'ici là, utilise une autre IA ou demande-lui de l'augmenter."
        )
    return None


@dataclass(frozen=True)
class Guard:
    """Vérifie en base, avant chaque appel, que la connexion prêtée peut encore servir. Lève
    AIUnavailable sinon."""

    factory: Callable[[], Session]
    shared: SharedBy
    model: str

    def check(self) -> None:
        with self.factory() as session:
            # Compte suspendu par l'administrateur : son titulaire ne peut plus surveiller sa
            # dépense, ou ne doit plus se servir de l'IA d'un autre.
            people = [
                p
                for p in (
                    self.shared.owner_id,
                    self.shared.used_by_id,
                    self.shared.contributor_id,
                    self.shared.launcher_id,
                )
                if p is not None
            ]
            if session.scalar(select(User.id).where(User.id.in_(people), User.suspended).limit(1)):
                raise AIUnavailable(f"L'IA de {self.shared.owner} n'est plus disponible.")
            # Une IA prêtée par un ami, dans un contenu à plusieurs : les deux accords comptent.
            if self.shared.context is not None:
                self._check_grant(session, self.shared.context)
            if self.shared.share_id is not None or self.shared.context is None:
                self._check_share(session)

    def _check_grant(self, session: Session, context: AIContext) -> None:
        user_id = self.shared.contributor_id or self.shared.owner_id
        grant = find_grant(session, context, user_id)
        name = self.shared.owner
        if user_id != self.shared.owner_id:
            user = session.get(User, user_id)
            name = user.username if user and user.username else "un participant"
        if grant is None:
            raise AIUnavailable(f"{name} ne prête plus son IA ici.")
        if not grant_left(session, context, grant):
            raise AIUnavailable(f"L'IA de {name} a atteint sa limite ici.")

    def _check_share(self, session: Session) -> None:
        if why := loan_problem(session, self.shared, self.model):
            raise AIUnavailable(why)


class SharedProvider:
    """Fournisseur d'une connexion partagée : contrôle avant l'appel, jetons estimés si le
    fournisseur ne les donne pas, clé et adresse retirées des messages d'erreur."""

    def __init__(self, inner: Provider, conn: Connection, guard: Guard | None) -> None:
        self.inner = inner
        self.name = inner.name
        self.vision = sees_images(inner)
        self._guard = guard
        host = urlsplit(conn.base_url).hostname if conn.base_url else None
        self._hidden = [text for text in (conn.secret, conn.base_url, host) if text]

    async def complete_json(self, system: str, prompt: str, schema: dict[str, Any]) -> Any:
        return await self._call(
            lambda: self.inner.complete_json(system, prompt, schema),
            f"{system}{prompt}{json.dumps(schema)}",
        )

    async def complete_json_images(
        self, system: str, prompt: str, schema: dict[str, Any], images: Sequence[Image]
    ) -> Any:
        inner: Any = self.inner
        return await self._call(
            lambda: inner.complete_json_images(system, prompt, schema, images),
            f"{system}{prompt}{json.dumps(schema)}",
        )

    async def _call(self, call: Callable[[], Awaitable[Any]], sent: str) -> Any:
        if self._guard is None:
            raise AIError("IA partagée : appel impossible sans suivi de la limite.")
        self._guard.check()
        reports: list[meter.Report] = []
        try:
            with meter.collect() as reports:
                answer = await call()
        except AIError as exc:
            raise type(exc)(self._clean(str(exc))) from exc
        finally:
            # Transmis au compteur du compte, même après un échec (ces jetons sont payés).
            for r in reports:
                meter.report(r.input_tokens, r.output_tokens, r.cost_usd)
        if not any(r.input_tokens or r.output_tokens for r in reports):
            written = json.dumps(answer, ensure_ascii=False)
            meter.report(len(sent) // CHARS_PER_TOKEN, len(written) // CHARS_PER_TOKEN)
        return answer

    def _clean(self, message: str) -> str:
        for text in self._hidden:
            message = message.replace(text, "…")
        return message
