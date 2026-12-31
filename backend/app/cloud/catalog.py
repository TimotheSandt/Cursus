"""Catalogue des sessions GPU (GPU-03) : instances GPU d'OVH, grands modèles open source et
estimations (mémoire nécessaire, GPU choisi, démarrage).

Prix OVH HT à l'heure relevés le 2026-12-20 (page Public Cloud, région GRA). Tailles des
poids lues sur Hugging Face le 2026-12-20 (nombre de paramètres × octets par paramètre du
format publié). Les temps de démarrage sont des estimations, pas des mesures.
"""

import math
import re
from dataclasses import dataclass

import httpx2

PRICES_DATE = "2026-12-20"


@dataclass(frozen=True)
class GpuFlavor:
    name: str  # nom OVH (« h100-380 »), traduit en identifiant par l'API d'OVH
    label: str
    gpus: int
    vram_gb: int  # mémoire GPU totale
    eur_per_hour: float  # HT


FLAVORS: tuple[GpuFlavor, ...] = (
    GpuFlavor("l4-90", "1 × NVIDIA L4 (24 Go)", 1, 24, 0.75),
    GpuFlavor("l40s-90", "1 × NVIDIA L40S (48 Go)", 1, 48, 1.40),
    GpuFlavor("h100-380", "1 × NVIDIA H100 (80 Go)", 1, 80, 2.80),
    GpuFlavor("h100-1520", "4 × NVIDIA H100 (320 Go)", 4, 320, 11.20),
    GpuFlavor("h200-1920", "8 × NVIDIA H200 (1 128 Go)", 8, 1128, 42.00),
)
FLAVOR_NAMES = tuple(f.name for f in FLAVORS)
# Proposées par défaut à l'administrateur (les plus chères sont à autoriser exprès).
DEFAULT_ALLOWED = ("l4-90", "l40s-90", "h100-380")


@dataclass(frozen=True)
class GpuModel:
    repo: str  # dépôt Hugging Face
    label: str
    params_b: float  # milliards de paramètres
    weights_gb: float  # taille des poids téléchargés


MODELS: tuple[GpuModel, ...] = (
    GpuModel("openai/gpt-oss-20b", "gpt-oss 20B (OpenAI)", 20.9, 13.8),
    GpuModel("mistralai/Mistral-Small-3.2-24B-Instruct-2506", "Mistral Small 3.2 24B", 24.0, 48.0),
    GpuModel("Qwen/Qwen3-30B-A3B-Instruct-2507", "Qwen3 30B-A3B Instruct", 30.5, 61.1),
    GpuModel("Qwen/Qwen3-32B", "Qwen3 32B", 32.8, 65.5),
    GpuModel("openai/gpt-oss-120b", "gpt-oss 120B (OpenAI)", 116.8, 65.3),
    GpuModel("Qwen/Qwen3-235B-A22B-Instruct-2507-FP8", "Qwen3 235B-A22B (FP8)", 235.1, 236.0),
    GpuModel("deepseek-ai/DeepSeek-V3.1", "DeepSeek V3.1 (FP8)", 684.5, 688.0),
    GpuModel("Qwen/Qwen3.5-397B-A17B", "Qwen3.5 397B-A17B", 403.4, 807.0),
)
_MODELS = {m.repo.lower(): m for m in MODELS}

HF_REPO = re.compile(r"^[A-Za-z0-9][\w.-]{0,95}/[\w.-]{1,95}$")

# Démarrage : création de l'instance et installation (Docker, image vLLM), puis
# téléchargement des poids et chargement en mémoire GPU.
BOOT_MINUTES = 12
DOWNLOAD_GB_PER_MINUTE = 12.0  # environ 200 Mo/s depuis Hugging Face
LOAD_GB_PER_MINUTE = 60.0


def known_model(repo: str) -> GpuModel | None:
    return _MODELS.get(repo.lower())


def flavor(name: str) -> GpuFlavor | None:
    return next((f for f in FLAVORS if f.name == name), None)


def need_gb(weights_gb: float) -> int:
    """Mémoire GPU nécessaire : les poids + environ 15 % et 3 Go pour le cache des requêtes."""
    return math.ceil(weights_gb * 1.15 + 3)


def fits(f: GpuFlavor, weights_gb: float) -> bool:
    return f.vram_gb >= need_gb(weights_gb)


def auto_flavor(weights_gb: float, allowed: list[str] | tuple[str, ...]) -> GpuFlavor | None:
    """GPU autorisé le moins cher qui peut porter le modèle (None : aucun)."""
    fitting = [f for f in FLAVORS if f.name in allowed and fits(f, weights_gb)]
    return min(fitting, key=lambda f: f.eur_per_hour) if fitting else None


def startup_minutes(weights_gb: float) -> int:
    return math.ceil(
        BOOT_MINUTES + weights_gb / DOWNLOAD_GB_PER_MINUTE + weights_gb / LOAD_GB_PER_MINUTE
    )


def startup_eur(weights_gb: float, f: GpuFlavor) -> float:
    return round(startup_minutes(weights_gb) / 60 * f.eur_per_hour, 2)


async def hf_weights_gb(
    repo: str, transport: httpx2.AsyncBaseTransport | None = None
) -> float | None:
    """Taille des poids (fichiers .safetensors) d'un dépôt Hugging Face public, ou None."""
    if not HF_REPO.match(repo):
        return None
    url = f"https://huggingface.co/api/models/{repo}?blobs=true"
    try:
        async with httpx2.AsyncClient(transport=transport, timeout=15.0) as client:
            response = await client.get(url)
        if response.status_code != 200:
            return None
        data = response.json()
    except (httpx2.HTTPError, ValueError):
        return None
    siblings = data.get("siblings") if isinstance(data, dict) else None
    total = 0
    for item in siblings or []:
        if not isinstance(item, dict):
            continue
        name, size = item.get("rfilename"), item.get("size")
        if isinstance(name, str) and name.endswith(".safetensors") and isinstance(size, int):
            total += size
    return round(total / 1e9, 1) if total else None
