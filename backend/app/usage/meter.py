"""Compteur d'usage des IA.

Chaque fournisseur signale les jetons de ses réponses avec `report` ; le fournisseur nommé
d'un compte (ai.roles.LabeledProvider) les recueille avec `collect` et les enregistre avec
`save`, rattachés au contexte courant : cours, niveau et usage (plan, leçon, relecture…),
posé par les services avec `context`.

Le contexte et les relevés passent par des ContextVar : ils suivent l'appel en cours, y
compris dans les générations en arrière-plan, sans changer la signature des fournisseurs.
"""

import logging
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, replace
from typing import Any

from sqlalchemy.orm import Session

from app.usage.pricing import FREE_KINDS, HIGHEST_PRICE, Price, find_price

logger = logging.getLogger("cursus.usage")


@dataclass(frozen=True)
class Report:
    """Jetons d'une réponse ; `cost_usd` quand le fournisseur donne lui-même le coût."""

    input_tokens: int
    output_tokens: int
    cost_usd: float | None = None


@dataclass(frozen=True)
class Context:
    """Ce à quoi servent les appels en cours."""

    purpose: str = "other"
    course_id: int | None = None
    course_title: str | None = None
    level_id: int | None = None
    level_title: str | None = None
    level: str | None = None


_reports: ContextVar[list[Report] | None] = ContextVar("ai_usage_reports", default=None)
# Context est figé (frozen) : le partager comme valeur par défaut est sans risque.
_context: ContextVar[Context] = ContextVar("ai_usage_context", default=Context())  # noqa: B039


def report(
    input_tokens: int | None, output_tokens: int | None, cost_usd: float | None = None
) -> None:
    """Signale les jetons d'une réponse (sans effet hors d'un `collect`)."""
    sink = _reports.get()
    if sink is not None:
        sink.append(Report(max(0, input_tokens or 0), max(0, output_tokens or 0), cost_usd))


@contextmanager
def collect() -> Iterator[list[Report]]:
    sink: list[Report] = []
    token = _reports.set(sink)
    try:
        yield sink
    finally:
        _reports.reset(token)


@contextmanager
def context(**changes: object) -> Iterator[Context]:
    """Précise le contexte des appels faits dans le bloc (les champs non donnés sont gardés)."""
    current = replace(_context.get(), **changes)  # type: ignore[arg-type]
    token = _context.set(current)
    try:
        yield current
    finally:
        _context.reset(token)


def current() -> Context:
    return _context.get()


@dataclass(frozen=True)
class Meter:
    """Où enregistrer l'usage d'une IA de compte : base, compte, connexion et modèle."""

    factory: Callable[[], Session]
    user_id: int
    kind: str
    connection: str
    model: str
    # Connexion du compte (ai_connections.id) : garde ses coûts ensemble quand on la renomme.
    connection_id: int | None = None
    # Connexion partagée : compte qui paie, et son tarif pour ce modèle.
    paid_by_id: int | None = None
    price: Price | None = None
    # Contenu écrit à plusieurs (ai/pool.py) : « room » ou « course », et son identifiant.
    context_kind: str | None = None
    context_id: int | None = None
    # Compte dont c'était le tour : sa limite pour ce contenu compte l'appel.
    contributor_id: int | None = None

    def save(self, reports: list[Report]) -> None:
        """Enregistre les relevés ; une panne ici ne doit jamais faire échouer la génération."""
        if not reports:
            return
        from app.models import AIUsage

        ctx = current()
        try:
            with self.factory() as session:
                for r in reports:
                    cost, source = self._cost(r)
                    session.add(
                        AIUsage(
                            user_id=self.user_id,
                            provider_kind=self.kind,
                            connection=self.connection[:100],
                            connection_id=self.connection_id,
                            model=self.model[:200],
                            purpose=ctx.purpose,
                            course_id=ctx.course_id,
                            course_title=(ctx.course_title or None) and ctx.course_title[:300],
                            level_id=ctx.level_id,
                            level_title=(ctx.level_title or None) and ctx.level_title[:300],
                            level=ctx.level,
                            input_tokens=r.input_tokens,
                            output_tokens=r.output_tokens,
                            cost_usd=cost,
                            cost_source=source,
                            paid_by_id=self.paid_by_id,
                            context_kind=self.context_kind,
                            context_id=self.context_id,
                            contributor_id=self.contributor_id,
                        )
                    )
                session.commit()
        except Exception:
            logger.exception("Usage IA non enregistré (compte %s)", self.user_id)

    def _cost(self, r: Report) -> tuple[float | None, str]:
        if self.paid_by_id is None:
            cost, source = _cost(self.kind, self.model, r)
            if self.context_kind is not None and source in ("price", "none"):
                # Même coût figé que pour un prêt, pour la limite de l'accord ; `source` reste :
                # la page Coûts recalcule avec les tarifs du compte.
                cost = (self.price or HIGHEST_PRICE).cost(r.input_tokens, r.output_tokens)
            return cost, source
        # Coût figé, toujours connu (à défaut, le tarif le plus haut) : c'est lui que compte la
        # limite du partage.
        if r.cost_usd is not None:
            return r.cost_usd, "share"
        price = self.price or HIGHEST_PRICE
        return price.cost(r.input_tokens, r.output_tokens), "share"


def _cost(kind: str, model: str, r: Report) -> tuple[float | None, str]:
    if kind in FREE_KINDS:
        return 0.0, "free"
    if r.cost_usd is not None:
        return r.cost_usd, "provider"
    price = find_price(model)
    if price is None:
        return None, "none"
    return price.cost(r.input_tokens, r.output_tokens), "price"


def of(course: Any, level: Any = None) -> dict[str, Any]:
    """Champs de contexte d'un cours (models.Course) et, s'il est donné, d'un de ses niveaux
    (models.CourseLevel)."""
    return {
        "course_id": course.id,
        "course_title": course.title,
        "level_id": level.id if level is not None else None,
        "level_title": level.title if level is not None else None,
        "level": level.level if level is not None else None,
    }
