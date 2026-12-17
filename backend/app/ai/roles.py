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
from app.usage import meter

ROLES: tuple[str, ...] = ("main", "light", "review")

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

    async def complete_json(self, system: str, prompt: str, schema: dict[str, Any]) -> Any:
        if self.usage is None:
            return await self.inner.complete_json(system, prompt, schema)
        with meter.collect() as reports:
            try:
                return await self.inner.complete_json(system, prompt, schema)
            finally:
                # Même en cas d'échec : les jetons d'une réponse invalide sont payés.
                self.usage.save(reports)


def label_of(provider: Provider) -> str:
    label = getattr(provider, "label", None)
    return label if isinstance(label, str) and label else provider.name


@dataclass(frozen=True)
class AISet:
    """IA d'un compte pour une génération."""

    main: Provider
    light: Provider | None = None
    review: Provider | None = None
    # Niveaux de module confiés à l'IA économique.
    light_levels: frozenset[str] = field(default_factory=frozenset)
    # Relire chaque leçon dès qu'elle est écrite.
    review_auto: bool = False

    def writer(self, kind: str, level: str) -> Provider:
        """IA qui écrit une leçon (« lesson », « test » ou « exam ») d'un module de ce niveau.
        L'examen final reprend tout le cours : toujours l'IA principale."""
        if self.light is not None and kind != "exam" and level in self.light_levels:
            return self.light
        return self.main
