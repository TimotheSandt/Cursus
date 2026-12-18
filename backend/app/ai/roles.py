"""IA par rôle : un compte peut confier le plan, les leçons simples et la relecture à des
IA (ou des modèles) différentes.

- « main » : IA principale. Écrit toujours le plan, l'examen final, les leçons non simples ;
  sert aussi au tuteur et à la vérification avant publication. Obligatoire.
- « light » : IA économique, facultative. Écrit les leçons et tests des modules simples
  (niveau inférieur ou égal au seuil choisi par le compte).
- « review » : IA de revue, facultative. Relit chaque leçon : problèmes, suggestions,
  idées d'exercices.
"""

from dataclasses import dataclass, field
from typing import Any, Literal

from app.ai.base import Provider

ROLES: tuple[str, ...] = ("main", "light", "review")

# Niveaux des modules, du plus simple au plus dur (mêmes noms que courses.schemas.Level).
LevelName = Literal["debutant", "intermediaire", "avance", "expert"]
LEVELS: tuple[str, ...] = ("debutant", "intermediaire", "avance", "expert")


class LabeledProvider:
    """Fournisseur avec un nom lisible (« Gemini · gemini-3.5-flash »), gardé avec la leçon."""

    def __init__(self, inner: Provider, label: str) -> None:
        self.inner = inner
        self.name = inner.name
        self.label = label

    async def complete_json(self, system: str, prompt: str, schema: dict[str, Any]) -> Any:
        return await self.inner.complete_json(system, prompt, schema)


def label_of(provider: Provider) -> str:
    label = getattr(provider, "label", None)
    return label if isinstance(label, str) and label else provider.name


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
    # Relire chaque leçon dès qu'elle est écrite.
    review_auto: bool = False
    # Tours « relecture → réécriture par l'IA qui a écrit » (0 : relecture seule).
    review_iterations: int = 0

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
