"""Estimation de l'impact carbone des appels d'IA, à partir des jetons.

C'est un ORDRE DE GRANDEUR : les fournisseurs ne publient ni l'énergie par appel ni la taille
de la plupart de leurs modèles. La méthode est volontairement simple et lisible :

    énergie (Wh) = jetons de sortie / 1000 × E_classe + jetons d'entrée / 1000 × E_classe × 5 %
    émissions (g CO2e) = énergie (kWh) × intensité carbone de l'électricité

- E_classe : énergie par millier de jetons générés, centre de salle (PUE) compris, selon la
  classe du modèle devinée d'après son nom (petit, moyen, grand). Valeurs calées sur :
  * Google (août 2025, « Measuring the environmental impact of AI inference ») : prompt texte
    médian de Gemini Apps = 0,24 Wh et 0,03 g CO2e (méthode complète : puces au repos, CPU,
    RAM, PUE 1,09) ;
  * Mistral AI (juillet 2025, analyse de cycle de vie de Mistral Large 2) : réponse de
    400 jetons = 1,14 g CO2e (inférence seule, cycle de vie compris).
- La lecture du contexte (entrée) coûte bien moins par jeton que la génération : 5 % de la
  sortie, hypothèse prudente.
- Intensité carbone : moyenne mondiale 2025, 458 g CO2e/kWh sur le cycle de vie (Ember,
  Global Electricity Review 2026). Les centres de données réels sont souvent plus propres
  (Google déclare un facteur « market-based » bien plus bas) : l'estimation est donc plutôt
  haute pour les grands fournisseurs.
- Modèle local (Ollama) : même calcul (l'ordinateur consomme aussi de l'électricité).

Ne pas présenter ces chiffres comme une mesure : l'interface dit « estimation » et renvoie
à cette méthode.
"""

import re
from dataclasses import dataclass
from functools import lru_cache

from app.usage.pricing import normalize

METHOD_DATE = "2026-12-18"
GRID_G_PER_KWH = 458.0
INPUT_SHARE = 0.05

# Énergie (Wh) par millier de jetons générés, PUE compris.
CLASS_WH_PER_KTOK: dict[str, float] = {"small": 0.4, "medium": 1.2, "large": 3.0}
CLASS_LABELS: dict[str, str] = {"small": "petit", "medium": "moyen", "large": "grand"}

# Débuts de mots dans le nom du modèle (« gemini-3.1-flash-lite » : gemini, 3, 1, flash,
# lite), testés dans cet ordre : petit, grand, moyen.
_SMALL = ("haiku", "lite", "mini", "nano", "small", "luna", "tiny", "gemma", "phi")
_LARGE = ("opus", "fable", "mythos", "large", "astra", "ultra")
_MEDIUM = ("sonnet", "pro", "medium", "flash", "sol", "codestral")
# Indices assez longs pour valoir aussi en début de mot (« gemma3 », « phi4 », « opus4 ») ;
# les autres doivent être un mot entier (« mini », pas « minimax »).
_PREFIXES = frozenset({"haiku", "gemma", "phi", "opus", "fable", "mythos", "sonnet", "codestral"})

SOURCES: list[dict[str, str]] = [
    {
        "title": "Google : Measuring the environmental impact of AI inference (2025)",
        "url": "https://cloud.google.com/blog/products/infrastructure/measuring-the-environmental-impact-of-ai-inference",
    },
    {
        "title": "Mistral AI : analyse de cycle de vie de Mistral Large 2 (2025)",
        "url": "https://mistral.ai/news/our-contribution-to-a-global-environmental-standard-for-ai",
    },
    {
        "title": "Ember : Global Electricity Review 2026 (intensité carbone mondiale)",
        "url": "https://ember-energy.org/latest-insights/global-electricity-review-2026/electricity-demand-and-supply-trends/",
    },
]


@lru_cache(maxsize=512)
def model_class(model: str) -> str:
    """Classe de taille d'un modèle : d'abord sa taille écrite dans le nom (« llama3.1:8b »,
    « gemma-2-27b »), sinon des indices du nom ; « medium » si rien ne correspond."""
    sizes = re.findall(r"(?:^|[-:_/ ])(\d+(?:\.\d+)?)b\b", model.lower())
    if sizes:
        size = float(sizes[-1])
        return "small" if size <= 15 else ("medium" if size <= 80 else "large")
    words = re.split(r"[-_:/. ]+", normalize(model).lower())
    for size_class, hints in (("small", _SMALL), ("large", _LARGE), ("medium", _MEDIUM)):
        if any(
            word == hint or word.startswith(hint) and hint in _PREFIXES
            for word in words
            for hint in hints
        ):
            return size_class
    return "medium"


@dataclass(frozen=True)
class Footprint:
    energy_wh: float
    co2_g: float


def footprint(model: str, input_tokens: float, output_tokens: float) -> Footprint:
    per_ktok = CLASS_WH_PER_KTOK[model_class(model)]
    energy = (output_tokens + input_tokens * INPUT_SHARE) / 1000 * per_ktok
    return Footprint(energy, energy / 1000 * GRID_G_PER_KWH)
