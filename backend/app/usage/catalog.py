"""Tarifs et modèles à jour : relevé automatique d'un catalogue public.

Les API des fournisseurs donnent la liste de leurs modèles, jamais leurs prix (sauf OpenRouter,
qui donne le coût de chaque appel). Les prix viennent donc du catalogue de LiteLLM, un fichier
JSON public tenu à jour sur GitHub, relu plusieurs fois par jour. Rien du compte n'y est envoyé.

Le dernier relevé est gardé en base (table price_catalog) : après un redémarrage ou si la source
est en panne, les derniers prix connus servent toujours. Ces prix comptent la limite d'une IA
prêtée : un prix absent, nul ou aberrant est écarté, jamais deviné.
"""

import asyncio
import json
import logging
import math
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any

import httpx2
from sqlalchemy.orm import Session

from app.models import PriceCatalog
from app.usage import pricing
from app.usage.pricing import PRICES, Listed, Live

logger = logging.getLogger("cursus.usage")

# Fournisseurs relevés (« litellm_provider »). Pas les revendeurs : le même modèle y a un autre
# prix, et une connexion « compatible OpenAI » ne dit pas chez qui elle va.
PROVIDERS = ("anthropic", "gemini", "openai", "mistral")
# Modèles qui écrivent du texte (pas les images, la voix, les embeddings…).
_MODES = frozenset({"chat", "responses"})

REFRESH_EVERY = timedelta(hours=6)
# Délai entre deux regards sur l'heure du dernier relevé : aussi celui d'un nouvel essai.
TICK_SECONDS = 1800.0
MAX_BYTES = 40_000_000
MAX_PRICE = 10_000.0
# Un prix divisé ou multiplié par plus que cela d'un coup est pris pour une erreur de la source.
MAX_JUMP = 10.0
_TIMEOUT = httpx2.Timeout(60.0, connect=15.0)


class CatalogError(Exception):
    """Source injoignable ou incohérente : les derniers prix connus restent."""


@dataclass
class Source:
    """Remplaçable dans les tests (httpx2.MockTransport)."""

    transport: httpx2.AsyncBaseTransport | None = None


source = Source()


def _per_mtok(value: Any) -> float | None:
    """Dollars par million de jetons ; None si absent, nul ou aberrant."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    price = value * 1e6
    if not math.isfinite(price) or not 0 < price <= MAX_PRICE:
        return None
    return round(price, 6)


def _jumps(new: float, old: float) -> bool:
    return old > 0 and not old / MAX_JUMP <= new <= old * MAX_JUMP


def _retired(value: Any, today: date) -> bool:
    try:
        return date.fromisoformat(str(value)) <= today
    except ValueError:
        return False


def parse(body: Any, previous: Mapping[str, Listed], today: date) -> dict[str, Listed]:
    """Modèles du catalogue, complétés des modèles déjà connus qui n'y sont plus (sans les
    proposer). CatalogError si un fournisseur manque en entier : fichier tronqué ou changé."""
    if not isinstance(body, dict):
        raise CatalogError("format inattendu")
    out: dict[str, Listed] = {}
    for key, item in body.items():
        if not isinstance(item, dict) or item.get("mode") not in _MODES:
            continue
        provider = item.get("litellm_provider")
        if provider not in PROVIDERS:
            continue
        # « us/claude-… », « fast/… » : variantes à un autre prix, écartées.
        name = key.removeprefix(f"{provider}/").lower()
        if not re.fullmatch(r"[^\s/]{1,200}", name):
            continue
        read, written = (
            _per_mtok(item.get("input_cost_per_token")),
            _per_mtok(item.get("output_cost_per_token")),
        )
        if read is None or written is None:
            continue
        known = previous.get(name) or PRICES.get(name)
        if known and (_jumps(read, known.input_per_mtok) or _jumps(written, known.output_per_mtok)):
            logger.warning("Tarif de %s ignoré (%s / %s $) : écart trop grand", name, read, written)
            read, written = known.input_per_mtok, known.output_per_mtok
        out[name] = Listed(
            read, written, provider, current=not _retired(item.get("deprecation_date"), today)
        )
    missing = [p for p in PROVIDERS if not any(m.provider == p for m in out.values())]
    if missing:
        raise CatalogError(f"aucun tarif pour {', '.join(missing)}")
    for name, old in previous.items():
        if name not in out:
            out[name] = Listed(old.input_per_mtok, old.output_per_mtok, old.provider, False)
    return out


async def fetch(url: str) -> Any:
    try:
        async with (
            httpx2.AsyncClient(
                timeout=_TIMEOUT, follow_redirects=False, transport=source.transport
            ) as client,
            client.stream("GET", url) as response,
        ):
            if response.status_code != 200:
                raise CatalogError(f"réponse {response.status_code}")
            raw = bytearray()
            async for piece in response.aiter_bytes():
                raw += piece
                if len(raw) > MAX_BYTES:
                    raise CatalogError("fichier trop volumineux")
    except httpx2.HTTPError as exc:
        raise CatalogError(type(exc).__name__) from exc
    try:
        return json.loads(raw)
    except ValueError as exc:
        raise CatalogError("JSON illisible") from exc


def load(session: Session) -> Live | None:
    """Dernier relevé enregistré, mis en service pour ce processus."""
    row = session.get(PriceCatalog, 1)
    if row is None:
        return None
    # SQLite (tests) rend une date sans fuseau.
    at = row.fetched_at if row.fetched_at.tzinfo else row.fetched_at.replace(tzinfo=UTC)
    models = {name: Listed(**values) for name, values in row.models.items()}
    live = Live(at, models)
    pricing.set_live(live)
    return live


def store(session: Session, models: Mapping[str, Listed], now: datetime) -> None:
    row = session.get(PriceCatalog, 1) or PriceCatalog(id=1)
    row.fetched_at = now
    row.models = {name: vars(m) for name, m in models.items()}
    session.add(row)
    session.commit()
    pricing.set_live(Live(now, dict(models)))


async def refresh(factory: Callable[[], Session], url: str, now: datetime | None = None) -> bool:
    """Relit le catalogue s'il a plus de REFRESH_EVERY ; True si les tarifs ont été relevés."""
    now = now or datetime.now(UTC)

    def read() -> Live | None:
        with factory() as session:
            return load(session)

    live = await asyncio.to_thread(read)
    if live is not None and now - live.fetched_at < REFRESH_EVERY:
        return False
    body = await fetch(url)
    models = parse(body, live.models if live else {}, now.date())

    def write() -> None:
        with factory() as session:
            store(session, models, now)

    await asyncio.to_thread(write)
    logger.info("Tarifs des IA relevés : %d modèles", len(models))
    return True


async def keep_fresh(factory: Callable[[], Session], url: str) -> None:
    """Tâche de fond de l'API : une panne ne l'arrête pas, et ne touche pas aux prix connus."""
    while True:
        try:
            await refresh(factory, url)
        except CatalogError as exc:
            logger.warning("Tarifs des IA non relevés (%s) : derniers prix connus gardés", exc)
        except Exception:
            logger.exception("Tarifs des IA non relevés : derniers prix connus gardés")
        await asyncio.sleep(TICK_SECONDS)
