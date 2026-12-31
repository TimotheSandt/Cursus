"""IA de plusieurs comptes pour un contenu écrit à plusieurs (salon, cours à plusieurs auteurs).

Chaque compte donne son accord pour un contenu précis (`AIContext`), avec sa limite, et le retire
quand il veut. Les contributeurs passent à tour de rôle : le moins servi d'abord, à égalité celui
qui a servi il y a le plus longtemps. Un tour se réserve en base avant d'écrire et s'annule si
l'écriture échoue. Emploi :

    tried: set[int] = set()
    while (turn := pool.reserve(session, settings, factory, context, launcher_id, tried)):
        try:
            ... écrire avec turn.ai (un AISet) ...
            break
        except AIError:  # AIUnavailable : accord retiré ou limite atteinte, pas une panne
            pool.cancel(session, turn)
            tried.add(turn.user_id)

Règles :
- servent les connexions du contributeur, et celles qu'un ami lui prête : la dépense compte alors
  aussi dans la limite du prêt, au nom du contributeur, et l'ami la paie ;
- l'IA d'un autre que celui qui lance : clés API partageables seulement (registry.SHAREABLE) ;
- abonnement Claude (et Ollama) : seulement pour ce que son titulaire lance lui-même, même si le
  résultat est ensuite partagé (conditions d'Anthropic). `launcher_id` est donc toujours le compte
  qui a fait la demande, jamais un compte choisi par l'appelant ;
- l'accord et la limite sont revérifiés avant chaque appel ;
- l'appel est noté dans ai_usage au nom de celui qui lance (d'un prêt : au nom du contributeur),
  `paid_by_id` = le titulaire de l'IA, `contributor_id` = celui dont c'est le tour.

Qui peut donner son accord (être dans le salon, être co-auteur) se vérifie chez l'appelant.
"""

from collections.abc import Callable, Collection
from dataclasses import dataclass, replace

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.ai.base import AIError
from app.ai.registry import SHAREABLE, AIContext, Connection, SharedBy
from app.ai.roles import AISet
from app.ai.routes import _connections, _labels, build_set
from app.ai.sharing import context_spent, find_grant, grant_left, loan_problem
from app.config import Settings
from app.models import AIGrant, AITurn, User
from app.usage.service import custom_prices


@dataclass(frozen=True)
class Turn:
    """Tour réservé : contributeur choisi et ses IA."""

    id: int
    user_id: int
    ai: AISet


@dataclass(frozen=True)
class Contributor:
    user_id: int
    limit_usd: float | None
    spent_usd: float
    turns: int


def allow(session: Session, context: AIContext, user_id: int, limit_usd: float | None) -> None:
    """Donne son accord, ou change sa limite (None : sans limite)."""
    grant = find_grant(session, context, user_id)
    if grant is None:
        grant = AIGrant(context_kind=context.kind, context_id=context.id, user_id=user_id)
        session.add(grant)
    grant.limit_usd = limit_usd
    session.commit()


def withdraw(session: Session, context: AIContext, user_id: int) -> None:
    """Retire son accord : effet dès l'appel suivant. Ses tours passés restent comptés."""
    grant = find_grant(session, context, user_id)
    if grant is not None:
        session.delete(grant)
        session.commit()


def close(session: Session, context: AIContext) -> None:
    """Fin du contenu (salon fermé, cours supprimé) : accords et tours effacés, sans commit."""
    for model in (AIGrant, AITurn):
        session.execute(
            delete(model).where(model.context_kind == context.kind, model.context_id == context.id)
        )


def _grants(session: Session, context: AIContext, *, lock: bool = False) -> list[AIGrant]:
    """Accords du contenu, le moins servi d'abord."""
    stmt = (
        select(AIGrant)
        .where(AIGrant.context_kind == context.kind, AIGrant.context_id == context.id)
        .order_by(AIGrant.id)
    )
    # Verrou : deux réservations simultanées passent l'une après l'autre.
    grants = list(session.scalars(stmt.with_for_update() if lock else stmt))
    turns = {
        user_id: (count, last)
        for user_id, count, last in session.execute(
            select(AITurn.user_id, func.count(AITurn.id), func.max(AITurn.id))
            .where(AITurn.context_kind == context.kind, AITurn.context_id == context.id)
            .group_by(AITurn.user_id)
        )
    }
    return sorted(grants, key=lambda g: (*turns.get(g.user_id, (0, 0)), g.id))


def contributors(session: Session, context: AIContext) -> list[Contributor]:
    """Comptes d'accord, dans l'ordre où leur tour viendra (pour l'affichage)."""
    counts: dict[int, int] = {
        user_id: count
        for user_id, count in session.execute(
            select(AITurn.user_id, func.count(AITurn.id))
            .where(AITurn.context_kind == context.kind, AITurn.context_id == context.id)
            .group_by(AITurn.user_id)
        )
    }
    return [
        Contributor(
            g.user_id,
            g.limit_usd,
            context_spent(session, context, g.user_id),
            counts.get(g.user_id, 0),
        )
        for g in _grants(session, context)
    ]


def contributor_ai(
    session: Session,
    settings: Settings,
    factory: Callable[[], Session],
    context: AIContext,
    user_id: int,
    launcher_id: int,
) -> AISet | None:
    """IA d'un contributeur pour ce contenu, sans requête de sa part ; None s'il n'est pas
    d'accord, a atteint sa limite ou n'a pas d'IA utilisable ici."""
    try:
        return _build(session, settings, factory, context, user_id, launcher_id)
    except AIError:  # IA principale inutilisable (modèle sans tarif connu…)
        return None


def problem(
    session: Session,
    settings: Settings,
    factory: Callable[[], Session],
    context: AIContext,
    user_id: int,
) -> str | None:
    """Pourquoi les IA de ce compte ne peuvent pas servir à ce qu'il lance ici, dit à lui seul
    (le message parle de ses réglages) ; None si elles le peuvent."""
    try:
        _build(session, settings, factory, context, user_id, user_id)
    except AIError as exc:
        return str(exc)
    return None


def _build(
    session: Session,
    settings: Settings,
    factory: Callable[[], Session],
    context: AIContext,
    user_id: int,
    launcher_id: int,
) -> AISet:
    user = session.get(User, user_id)
    grant = find_grant(session, context, user_id)
    if user is None or user.suspended or grant is None:
        raise AIError("Ton IA ne participe pas ici.")
    if not grant_left(session, context, grant):
        spent = f"{context_spent(session, context, user_id):.2f}".replace(".", ",")
        raise AIError(f"Tu as déjà dépensé {spent} $ ici : choisis une limite plus haute.")
    shared = SharedBy(
        owner_id=user.id,
        owner=user.username or "un participant",
        owner_is_admin=user.is_admin,
        used_by_id=launcher_id,
        prices=custom_prices(session, user.id),
        context=context,
        contributor_id=user.id,
        launcher_id=launcher_id,
    )
    found = _connections(session, settings, user)
    if not found:
        raise AIError("Tu n'as pas encore d'IA : ajoutes-en une dans Réglages.")
    connections: dict[int, Connection] = {}
    problems: list[str] = []
    for conn_id, conn in found.items():
        if conn.shared is None:
            if not shared.lent or conn.kind in SHAREABLE:
                connections[conn_id] = replace(conn, shared=shared)
            continue
        # Prêtée par un ami : le prêt garde son titulaire, ses tarifs et sa limite.
        if why := loan_problem(session, conn.shared):
            problems.append(why)
            continue
        loan = replace(
            conn.shared, context=context, contributor_id=user.id, launcher_id=launcher_id
        )
        connections[conn_id] = replace(conn, shared=loan)
    labels = _labels(session, user)
    if shared.lent:
        labels |= {
            conn_id: f"{conn.kind_label} (de {shared.owner})"
            for conn_id, conn in connections.items()
            if conn.shared is shared
        }
    ai = build_set(session, user, connections, labels, factory)
    if ai is None:
        raise AIError(
            " ".join(problems) or "La configuration de ton IA est à compléter dans Réglages."
        )
    return ai


def reserve(
    session: Session,
    settings: Settings,
    factory: Callable[[], Session],
    context: AIContext,
    launcher_id: int,
    exclude: Collection[int] = (),
) -> Turn | None:
    """Réserve le tour du contributeur le moins servi qui peut écrire (hors `exclude`) ; None si
    personne ne peut. À annuler (`cancel`) si l'écriture échoue."""
    for grant in _grants(session, context, lock=True):
        if grant.user_id in exclude:
            continue
        ai = contributor_ai(
            session,
            settings,
            factory,
            context,
            grant.user_id,
            launcher_id,
        )
        if ai is None:
            continue
        turn = AITurn(context_kind=context.kind, context_id=context.id, user_id=grant.user_id)
        session.add(turn)
        session.commit()
        return Turn(turn.id, grant.user_id, ai)
    session.commit()  # relâche le verrou
    return None


def cancel(session: Session, turn: Turn) -> None:
    session.execute(delete(AITurn).where(AITurn.id == turn.id))
    session.commit()
