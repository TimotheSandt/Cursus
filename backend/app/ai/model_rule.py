"""Modèles permis sur une connexion prêtée (AIP-19) : tous, seulement une liste, ou tous sauf
une liste. Le même modèle s'écrit de plusieurs façons (préfixe du fournisseur, date, « latest »),
donc la comparaison porte sur les noms ramenés à une même forme."""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal

from app.usage.pricing import normalize

Mode = Literal["all", "only", "except"]

# Même modèle, daté ou figé : « …-20261101 », « …@20261101 », « …-2026-11-01 », « …-001 ».
# Pas quatre chiffres (« mistral-large-2512 ») : là, c'est une autre version.
_DATED = re.compile(r"[-@](?:\d{8}|\d{4}-\d{2}-\d{2}|\d{3})$")
_LATEST = "-latest"
# Une version à quatre chiffres, que « …-latest » peut désigner.
_VERSION = re.compile(r"-\d{4}$")
# Choisit lui-même un modèle parmi tous : contournerait une interdiction.
_ROUTERS = frozenset({"openrouter/auto"})


def _base(model: str) -> str:
    return _DATED.sub("", normalize(model))


@dataclass(frozen=True)
class ModelRule:
    mode: Mode = "all"
    names: tuple[str, ...] = ()

    def allows(self, model: str) -> bool:
        if self.mode == "all":
            return True
        listed = {_base(name) for name in self.names}
        if self.mode == "only":
            return _base(model) in listed
        if model.strip().lower() in _ROUTERS:
            return False
        # Variante d'OpenRouter (« modele:free », « modele:nitro ») : le même modèle.
        listed = {name.split(":")[0] for name in listed}
        name = _base(model).split(":")[0]
        if name in listed:
            return False
        if name.endswith(_LATEST):
            # « latest » désigne peut-être la version interdite.
            stem = name.removesuffix(_LATEST)
            return all(stem != other and stem != _VERSION.sub("", other) for other in listed)
        return f"{name}{_LATEST}" not in listed and (
            f"{_VERSION.sub('', name)}{_LATEST}" not in listed
        )

    def keep(self, models: Iterable[str]) -> list[str]:
        return [m for m in models if self.allows(m)]

    def default(self, wanted: str, known: Iterable[str]) -> str:
        """Modèle proposé d'office : celui de la connexion s'il est permis, sinon le premier
        permis (« » s'il n'y en a pas)."""
        if self.allows(wanted):
            return wanted
        return next(iter(self.names if self.mode == "only" else self.keep(known)), "")

    def offered(self, known: Iterable[str]) -> list[str]:
        """Modèles à proposer à la saisie."""
        return list(self.names) if self.mode == "only" else self.keep(known)
