"""Tarifs intégrés des modèles, en dollars par million de jetons (entrée, sortie).

Relevés du 2026-12-17 au 2026-12-20 sur les pages de prix publiques des fournisseurs (tarif
standard, requêtes courtes). Ils changent : un compte peut saisir son propre tarif pour un modèle
(table ai_prices), qui passe avant. Un modèle absent d'ici et sans tarif saisi a un coût
inconnu : ses jetons sont comptés, pas son prix.
"""

from collections.abc import Mapping
from dataclasses import dataclass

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

# Fournisseurs sans coût en argent : Ollama tourne sur la machine de l'élève ; l'abonnement
# Claude est déjà payé (le coût affiché est l'équivalent au tarif de l'API).
FREE_KINDS = frozenset({"ollama"})
SUBSCRIPTION_KINDS = frozenset({"claude_subscription"})


def normalize(model: str) -> str:
    """Nom du modèle sans préfixe de fournisseur (« anthropic/claude-… », « models/gemini-… »)."""
    return model.strip().lower().rsplit("/", 1)[-1]


def find_price(model: str, custom: Mapping[str, Price] | None = None) -> Price | None:
    """Tarif d'un modèle : celui du compte d'abord, puis le tarif intégré. Un nom daté ou
    suffixé (« claude-opus-5-5-20261101 », « gemini-2.5-flash-001 ») prend le tarif du plus
    long nom connu qui le commence."""
    if custom:
        if model in custom:
            return custom[model]
        lowered = {normalize(k): v for k, v in custom.items()}
        if normalize(model) in lowered:
            return lowered[normalize(model)]
    name = normalize(model)
    if name in PRICES:
        return PRICES[name]
    candidates = [k for k in PRICES if name.startswith(k + "-") or name.startswith(k + "@")]
    return PRICES[max(candidates, key=len)] if candidates else None
