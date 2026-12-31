"""IA par rôle : un compte peut confier le plan, les leçons simples et la relecture à des
IA (ou des modèles) différentes.

- « main » : IA principale. Écrit toujours le plan, l'examen final, les leçons non simples ;
  sert aussi au tuteur et à la vérification avant publication. Obligatoire.
- « light » : IA économique, facultative. Écrit les leçons et tests des modules simples
  (niveau inférieur ou égal au seuil choisi par le compte).
- « review » : IA de revue, facultative. Relit le contenu (par défaut un niveau entier, une
  fois qu'il est tout écrit) : problèmes, suggestions, idées d'exercices.
"""

import asyncio
from collections.abc import Coroutine, Sequence
from dataclasses import dataclass, field
from typing import Any, Literal

from app.ai.base import AITooSlow, Image, Provider, current_patience, sees_images
from app.usage import meter

ROLES: tuple[str, ...] = ("main", "light", "review")
# IA par défaut des assistants, choisies parmi les IA de secours (AIP-17) : l'assistant
# (discussion globale ou d'un cours) et la révision avec l'assistant, la même pour un cours
# et pour un cours « Révision d'examen ». Sans choix : IA principale.
USES: tuple[str, ...] = ("assistant", "coach")

# Niveaux des modules, du plus simple au plus dur (mêmes noms que courses.schemas.Level).
LevelName = Literal["debutant", "intermediaire", "avance", "expert"]
LEVELS: tuple[str, ...] = ("debutant", "intermediaire", "avance", "expert")


class LabeledProvider:
    """Fournisseur avec un nom lisible (« Gemini · gemini-3.5-flash »), gardé avec la leçon.
    Avec un compteur (`usage`), chaque appel enregistre ses jetons et son coût."""

    def __init__(self, inner: Provider, label: str, usage: meter.Meter | None = None) -> None:
        self.inner = inner
        self.name = inner.name
        self.label = label
        self.usage = usage
        self.vision = sees_images(inner)

    async def complete_json(self, system: str, prompt: str, schema: dict[str, Any]) -> Any:
        return await self._metered(self.inner.complete_json(system, prompt, schema))

    async def complete_json_images(
        self, system: str, prompt: str, schema: dict[str, Any], images: Sequence[Image]
    ) -> Any:
        inner = getattr(self.inner, "complete_json_images")  # noqa: B009
        return await self._metered(inner(system, prompt, schema, images))

    async def _metered(self, call: Coroutine[Any, Any, Any]) -> Any:
        if self.usage is None:
            return await self._in_time(call)
        with meter.collect() as reports:
            try:
                return await self._in_time(call)
            finally:
                # Même en cas d'échec : les jetons d'une réponse invalide sont payés.
                self.usage.save(reports)

    async def _in_time(self, call: Coroutine[Any, Any, Any]) -> Any:
        """L'appel, dans le temps donné par `patience` s'il y en a un."""
        given = current_patience()
        if given is None:
            return await call
        limit = asyncio.timeout(given.limit)
        try:
            async with limit:
                return await call
        except TimeoutError as exc:
            if not limit.expired():
                raise
            minutes = given.limit / 60
            raise AITooSlow(f"{self.label} : pas de réponse en {minutes:.0f} min.") from exc


def label_of(provider: Provider) -> str:
    label = getattr(provider, "label", None)
    return label if isinstance(label, str) and label else provider.name


# Ce que l'IA de revue lit d'un coup : une leçon, une section (module), un niveau entier ou
# le cours entier. Sauf « lecon », la relecture ne part que quand tout ce contenu est écrit.
ReviewScope = Literal["lecon", "section", "niveau", "cours"]
REVIEW_SCOPES: tuple[str, ...] = ("lecon", "section", "niveau", "cours")
DEFAULT_REVIEW_SCOPE = "niveau"

# Ce qu'une demande d'écriture génère par défaut : la leçon demandée seule, toute sa section
# ou tout son niveau (la leçon demandée d'abord).
GenerationUnit = Literal["lecon", "section", "niveau"]
GENERATION_UNITS: tuple[str, ...] = ("lecon", "section", "niveau")
DEFAULT_GENERATION_UNIT = "lecon"

# Nombre maximal de tours « relecture → réécriture » par leçon.
MAX_REVIEW_ITERATIONS = 5


def level_range(start: str, end: str) -> frozenset[str]:
    """Niveaux de `start` à `end` compris (vide si la plage est à l'envers)."""
    low, high = LEVELS.index(start), LEVELS.index(end)
    return frozenset(LEVELS[low : high + 1])


@dataclass(frozen=True)
class AISet:
    """IA d'un compte (ou d'un cours) pour une génération."""

    main: Provider
    light: Provider | None = None
    review: Provider | None = None
    # Niveaux confiés d'office à l'IA économique (plage « de … à … »).
    light_levels: frozenset[str] = field(default_factory=frozenset)
    # L'IA principale peut aussi confier à l'IA économique les modules qu'elle juge simples,
    # hors de la plage, sauf au niveau expert.
    light_auto: bool = False
    # Relire le contenu dès qu'il est écrit (en entier, selon `review_scope`).
    review_auto: bool = False
    # Tours « relecture → réécriture par l'IA qui a écrit » (0 : relecture seule).
    review_iterations: int = 0
    review_scope: str = DEFAULT_REVIEW_SCOPE
    generation_unit: str = DEFAULT_GENERATION_UNIT

    def writer(self, kind: str, level: str, simple: bool = False) -> Provider:
        """IA qui écrit une leçon (« lesson », « test », « recap » ou « exam ») d'un module de
        ce niveau. `simple` : l'IA principale a jugé le module assez simple pour l'IA
        économique. L'examen reprend tout le niveau : toujours l'IA principale."""
        if self.light is None or kind == "exam":
            return self.main
        if level in self.light_levels:
            return self.light
        if self.light_auto and simple and level != "expert":
            return self.light
        return self.main
