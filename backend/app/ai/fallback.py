"""IA de secours : quand l'IA d'un rôle échoue (fournisseur indisponible, quota, clé
refusée…), on essaie les autres IA d'une liste classée par le compte.

La liste range des couples « connexion + modèle », du plus fort au plus faible (par exemple
Opus, Sonnet, Gemini 4 Argon, Gemini 3, GPT OSS). Une IA qui échoue cède la place aux IA
placées PLUS BAS dans la liste, dans l'ordre ; si aucune ne répond, et seulement si le compte
l'autorise, on remonte vers les IA placées plus haut, de la plus proche à la plus lointaine.
Exemple : la revue est sur Argon et Argon ne répond pas → Gemini 3, puis GPT OSS, puis
(si autorisé) Sonnet, puis Opus.
"""

import logging
import time
from collections.abc import Awaitable, Callable, Hashable, Sequence
from typing import Any

from app.ai.base import (
    AIError,
    AITooSlow,
    AIUnavailable,
    Image,
    current_patience,
    sees_images,
)
from app.ai.roles import LabeledProvider

logger = logging.getLogger("cursus.ai")

# Après un échec, l'IA de secours qui a répondu passe en premier pendant ce délai (secondes) ;
# ensuite on redonne sa chance à l'IA du rôle (une panne ou une limite de débit passe vite).
RETRY_PRIMARY_AFTER = 180.0


def fallback_order[K: Hashable](ranking: Sequence[K], current: K, allow_up: bool) -> list[K]:
    """IA à essayer, dans l'ordre, quand `current` échoue. `current` absente de la liste :
    toute la liste est « plus bas » (on l'essaie de haut en bas)."""
    if current in ranking:
        at = list(ranking).index(current)
        below = list(ranking[at + 1 :])
        above = list(reversed(ranking[:at]))
    else:
        below, above = list(ranking), []
    order: list[K] = []
    for key in below + (above if allow_up else []):
        if key != current and key not in order:
            order.append(key)
    return order


class FallbackProvider(LabeledProvider):
    """IA d'un rôle avec ses IA de secours. Prend le nom, le libellé et le compteur de l'IA
    qui a répondu en dernier : une leçon écrite par une IA de secours porte son nom.

    Une IA de secours qui a répondu reste la première essayée pendant RETRY_PRIMARY_AFTER
    secondes (inutile de redemander à chaque leçon une IA en panne), puis l'IA du rôle est
    réessayée. Les appels d'un même fournisseur se font l'un après l'autre (pas d'appels en
    parallèle dans les générations) : le libellé lu après un appel est celui de cet appel.

    Avec des images (`complete_json_images`), seules les IA qui savent les lire sont
    essayées : une IA sans vision ne remplace pas une IA qui devait regarder l'image."""

    def __init__(
        self,
        primary: LabeledProvider,
        backups: Sequence[tuple[str, Callable[[], LabeledProvider]]],
    ) -> None:
        super().__init__(primary.inner, primary.label, primary.usage)
        self._labels = [primary.label] + [label for label, _ in backups]
        self._makers: list[Callable[[], LabeledProvider]] = [lambda: primary] + [
            make for _, make in backups
        ]
        self._built: dict[int, LabeledProvider] = {0: primary}
        self._start = 0
        self._since = 0.0
        # Trop lente une fois : l'IA du rôle n'est pas réessayée, chaque essai perdu se paie.
        self._too_slow = False

    @property
    def backup_labels(self) -> list[str]:
        return self._labels[1:]

    @property
    def vision(self) -> bool:
        """Vrai si au moins une IA de la chaîne lit les images (secours construits au besoin)."""
        for index in range(len(self._makers)):
            try:
                if sees_images(self._get(index)):
                    return True
            except AIError:
                continue
        return False

    @vision.setter
    def vision(self, value: bool) -> None:
        """Ignoré : la vision dépend de l'IA qui répondra (voir la propriété)."""

    def _get(self, index: int) -> LabeledProvider:
        if index not in self._built:
            self._built[index] = self._makers[index]()
        return self._built[index]

    def _use(self, provider: LabeledProvider) -> None:
        self.inner = provider.inner
        self.name = provider.name
        self.label = provider.label
        self.usage = provider.usage

    async def complete_json(self, system: str, prompt: str, schema: dict[str, Any]) -> Any:
        return await self._first_answer(lambda p: p.complete_json(system, prompt, schema))

    async def complete_json_images(
        self, system: str, prompt: str, schema: dict[str, Any], images: Sequence[Image]
    ) -> Any:
        return await self._first_answer(
            lambda p: p.complete_json_images(system, prompt, schema, images), needs_vision=True
        )

    async def _first_answer(
        self, call: Callable[[LabeledProvider], Awaitable[Any]], needs_vision: bool = False
    ) -> Any:
        count = len(self._makers)
        waited = time.monotonic() - self._since >= RETRY_PRIMARY_AFTER
        if self._start and waited and not self._too_slow:
            self._start = 0
        given = current_patience()
        tries = list(range(self._start, count)) + list(range(self._start))
        failures: list[tuple[str, AIError]] = []
        for index in tries:
            try:
                provider = self._get(index)
                if needs_vision and not sees_images(provider):
                    continue  # pas une panne : cette IA ne lit simplement pas les images
                result = await call(provider)
            except AIError as exc:
                if isinstance(exc, AITooSlow):
                    if given is not None and not given.backups:
                        raise
                    self._too_slow = self._too_slow or index == 0
                failures.append((self._labels[index], exc))
                if index != tries[-1]:
                    logger.warning(
                        "IA « %s » en échec, essai d'une IA de secours : %s",
                        self._labels[index],
                        exc,
                    )
                continue
            self._use(provider)
            if needs_vision and not failures:
                # Choisie pour sa vision, pas à cause d'une panne : l'IA de départ reste.
                return result
            if index != self._start:
                logger.info("IA de secours utilisée : %s", provider.label)
                self._since = time.monotonic()
            self._start = index
            return result
        if not failures:
            raise AIError("Aucune IA de la liste ne lit les images.")
        details = " ; ".join(f"{label} : {exc}" for label, exc in failures)
        # Rien que des IA prêtées qui ne le sont plus : pas une panne, l'appelant peut passer au
        # contributeur suivant. Rien que des IA trop lentes : il peut leur demander moins.
        error = next(
            (k for k in (AIUnavailable, AITooSlow) if all(isinstance(e, k) for _, e in failures)),
            AIError,
        )
        raise error(f"Aucune IA n'a répondu (secours compris). {details}")
