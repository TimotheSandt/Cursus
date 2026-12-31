"""Tarifs des modèles, en dollars par million de jetons (entrée, sortie).

Par priorité : tarif saisi par le compte (table ai_prices), dernier relevé automatique
(catalog.py), puis tarifs intégrés ci-dessous, relevés le 2026-12-17 sur les pages de prix
publiques des fournisseurs, qui servent tant qu'aucun relevé n'a réussi. Tarif standard,
requêtes courtes. Un modèle absent partout a un coût inconnu : ses jetons sont comptés, pas
son prix.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime

PRICES_DATE = "2026-12-20"


@dataclass(frozen=True)
class Price:
    input_per_mtok: float
    output_per_mtok: float

    def cost(self, input_tokens: int, output_tokens: int) -> float:
        return (input_tokens * self.input_per_mtok + output_tokens * self.output_per_mtok) / 1e6


PRICES: dict[str, Price] = {
    # Anthropic (platform.claude.com)
    "claude-fable-5-2": Price(8.0, 40.0),
    "claude-fable-5-1": Price(10.0, 50.0),
    "claude-fable-5": Price(10.0, 50.0),
    "claude-opus-5-5": Price(4.0, 20.0),
    "claude-opus-5": Price(5.0, 25.0),
    "claude-opus-4-8": Price(5.0, 25.0),
    "claude-opus-4-7": Price(5.0, 25.0),
    "claude-opus-4-6": Price(5.0, 25.0),
    "claude-sonnet-5-5": Price(2.0, 10.0),
    "claude-sonnet-5": Price(2.0, 10.0),
    "claude-sonnet-4-6": Price(3.0, 15.0),
    "claude-haiku-5-5": Price(0.10, 0.50),
    "claude-haiku-4-5": Price(1.0, 5.0),
    # Google (ai.google.dev/gemini-api/docs/pricing)
    "gemini-3.5-flash": Price(1.50, 9.0),
    "gemini-3.1-pro-preview": Price(2.0, 12.0),
    "gemini-3.1-flash-lite": Price(0.25, 1.50),
    "gemini-3-flash-preview": Price(0.50, 3.0),
    "gemini-2.5-pro": Price(1.25, 10.0),
    "gemini-2.5-flash": Price(0.30, 2.50),
    "gemini-2.5-flash-lite": Price(0.10, 0.40),
    # OpenAI
    "gpt-6.2-astra": Price(8.0, 40.0),
    "gpt-6.2-sol": Price(2.0, 10.0),
    "gpt-6.1-sol": Price(2.0, 10.0),
    "gpt-6.1-terra": Price(1.0, 5.0),
    "gpt-6-luna": Price(0.10, 0.50),
    "gpt-5-mini": Price(0.25, 2.0),
    "gpt-5-nano": Price(0.05, 0.40),
    # Mistral (docs.mistral.ai/models/pricing ; alias « -latest »)
    "mistral-large-latest": Price(0.50, 1.50),
    "mistral-medium-latest": Price(1.50, 7.50),
    "mistral-small-latest": Price(0.15, 0.60),
    "codestral-latest": Price(0.30, 0.90),
    # OVH AI Endpoints (ovhcloud.com/…/ai-endpoints/catalog, relevé le 2026-12-20). Un même
    # modèle servi ailleurs (« compatible OpenAI ») prend ce tarif, approximatif : un tarif
    # saisi par le compte passe avant.
    "gpt-oss-120b": Price(0.09, 0.47),
    "gpt-oss-20b": Price(0.05, 0.18),
    "qwen3.5-397b-a17b": Price(0.71, 4.25),
    "deepseek-v4.1-flash-1017": Price(0.31, 1.25),
    "qwen3.6-35b-a3b": Price(0.20, 1.33),
    "mistral-small-3.2-24b-instruct-2506": Price(0.10, 0.31),
}


@dataclass(frozen=True)
class Listed(Price):
    """Modèle du relevé automatique."""

    provider: str
    # False : retiré par le fournisseur ou sorti du catalogue ; son prix sert encore.
    current: bool = True


@dataclass(frozen=True)
class Live:
    """Dernier relevé automatique (catalog.py)."""

    fetched_at: datetime
    models: Mapping[str, Listed]


_live: Live | None = None


def set_live(live: Live | None) -> None:
    global _live
    _live = live


def prices_date() -> str:
    return _live.fetched_at.date().isoformat() if _live else PRICES_DATE


def is_live() -> bool:
    return _live is not None


def known_prices() -> dict[str, Price]:
    """Tarifs à afficher : le relevé (modèles encore proposés), complété des intégrés."""
    live = _live.models if _live else {}
    current = {name: m for name, m in live.items() if m.current}
    return dict(sorted({**{k: p for k, p in PRICES.items() if k not in live}, **current}.items()))


def current_models(provider: str) -> list[str]:
    """Modèles que ce fournisseur propose, d'après le dernier relevé."""
    if _live is None:
        return []
    return sorted(n for n, m in _live.models.items() if m.provider == provider and m.current)


def is_retired(model: str) -> bool:
    """Modèle que le dernier relevé dit retiré."""
    found = _live.models.get(normalize(model)) if _live else None
    return found is not None and not found.current


# Pour compter prudemment un appel dont le prix manque (limite d'une connexion partagée).
HIGHEST_PRICE = Price(
    max(p.input_per_mtok for p in PRICES.values()), max(p.output_per_mtok for p in PRICES.values())
)

# Fournisseurs sans coût en argent : Ollama tourne sur la machine de l'élève ; l'abonnement
# Claude est déjà payé (le coût affiché est l'équivalent au tarif de l'API).
FREE_KINDS = frozenset({"ollama"})
SUBSCRIPTION_KINDS = frozenset({"claude_subscription"})


def normalize(model: str) -> str:
    """Nom du modèle sans préfixe de fournisseur (« anthropic/claude-… », « models/gemini-… »)."""
    return model.strip().lower().rsplit("/", 1)[-1]


def custom_price(model: str, custom: Mapping[str, Price]) -> Price | None:
    """Tarif saisi par le compte pour ce modèle."""
    if model in custom:
        return custom[model]
    return {normalize(k): v for k, v in custom.items()}.get(normalize(model))


# Version datée ou alias d'un modèle du relevé. Rien de plus large : avec des centaines de noms,
# « gpt-6-nouveau » prendrait sinon le prix de « gpt-6 ».
_VERSION = re.compile(r"[-@](?:latest|\d{3,8}|\d{4}-\d{2}-\d{2}|\d{2}-\d{4})$")


def find_price(model: str, custom: Mapping[str, Price] | None = None) -> Price | None:
    """Tarif d'un modèle : celui du compte d'abord, puis le relevé automatique, puis le tarif
    intégré. Un nom daté ou suffixé (« claude-opus-5-5-20261101 », « gemini-2.5-flash-001 »)
    prend le tarif du plus long nom intégré qui le commence."""
    if custom and (own := custom_price(model, custom)) is not None:
        return own
    name = normalize(model)
    live = _live.models if _live else {}
    if name in live:
        return live[name]
    if name in PRICES:
        return PRICES[name]
    if (base := _VERSION.sub("", name)) in live:
        return live[base]
    candidates = [k for k in PRICES if name.startswith(k + "-") or name.startswith(k + "@")]
    return PRICES[max(candidates, key=len)] if candidates else None
