"""Long travail d'IA fait lot par lot (tags, recherche des doubles), avec relances (CUL-32).

Chaque IA a `CALL_LIMIT` pour répondre. Une IA trop lente est d'abord relancée avec un lot deux fois
plus petit ; si elle l'est encore, les IA de secours du compte prennent la suite (AIP-17). Une
autre panne passe tout de suite aux IA de secours, puis est retentée après une pause. Un lot fini
est enregistré par l'appelant : rien n'est refait. Le nombre de relances est limité, et compté dans
le coût annoncé (`calls`).

Les travaux qui ne se coupent pas en lots plus petits (écrire des questions, préparer une partie)
n'utilisent que `relayed` : une IA trop lente cède la place à la suivante.
"""

import asyncio
import logging
import math
from collections.abc import Awaitable, Callable, Sequence
from contextlib import AbstractContextManager
from typing import Protocol

from app.ai.base import AIError, AITooSlow, AIUnavailable, Provider, patience
from app.ai.roles import label_of

logger = logging.getLogger(__name__)

# Secondes laissées à chaque IA pour un appel.
CALL_LIMIT = 3 * 60.0
# Pareil pour écrire un lot de questions, plus long.
WRITE_LIMIT = 5 * 60.0
# Secondes avant de retenter après une panne (limite de débit, coupure).
PAUSE = 20.0
# Relances d'un même lot.
MAX_RETRIES = 2
RETRYING = "L'IA n'a pas répondu : nouvel essai."
SMALLER = "L'IA était trop lente : les lots sont plus petits."


def relayed(*, again: bool = True) -> AbstractContextManager[None]:
    """Chaque IA a `WRITE_LIMIT` par appel, puis la suivante prend la suite. Aucune à temps :
    l'appel est refait une fois (`again`), sans reprendre ce qui est déjà écrit."""
    return patience(WRITE_LIMIT, again=again)


class Progress(Protocol):
    done: int
    # Ce qui a changé en route, montré à l'administrateur.
    note: str | None


def _retries(lots: int) -> int:
    """Relances permises pour tout le travail."""
    return MAX_RETRIES + lots // 10 if lots else 0


def calls(count: int, size: int) -> int:
    """Appels au plus pour `count` éléments, relances comprises."""
    lots = math.ceil(count / size)
    return lots + _retries(lots)


async def run(
    items: Sequence[int],
    size: int,
    ai: Provider,
    work: Callable[[Sequence[int]], Awaitable[None]],
    job: Progress,
) -> None:
    """Fait `work` sur tous les éléments. Lève AIError quand les relances n'ont pas suffi."""
    usual = label_of(ai)
    left = _retries(math.ceil(len(items) / size))
    at = tries = 0
    while at < len(items):
        lot = items[at : at + size]
        try:
            with patience(CALL_LIMIT, backups=tries > 0):
                await work(lot)
        except AIError as exc:
            # Une IA prêtée qui ne l'est plus ne le redevient pas en quelques secondes.
            if tries == MAX_RETRIES or not left or isinstance(exc, AIUnavailable):
                raise
            tries, left = tries + 1, left - 1
            logger.warning("Lot de %d à refaire (relance %d) : %s", len(lot), tries, exc)
            if isinstance(exc, AITooSlow):
                size = max(1, math.ceil(len(lot) / 2))
                job.note = SMALLER
            else:
                job.note = RETRYING
                await asyncio.sleep(PAUSE)
            continue
        at, tries = at + len(lot), 0
        job.done = at
        if job.note == RETRYING:
            job.note = None
        if (now := label_of(ai)) != usual:
            job.note = f"« {usual} » ne répondait pas : « {now} » a pris le relais."
