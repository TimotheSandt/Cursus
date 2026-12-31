"""Types de fournisseurs d'IA qu'un compte peut configurer, et construction du fournisseur.

Chaque compte enregistre ses propres connexions (table ai_connections) : rien ne vient du
serveur. Cas particulier : l'abonnement Claude (token `claude setup-token`). Les conditions
d'Anthropic interdisent à une application de stocker les identifiants Claude.ai de ses
utilisateurs ou de faire passer leurs requêtes par un abonnement Free/Pro/Max ; l'abonnement
n'est donc proposé qu'à l'administrateur, pour son propre usage.
"""

from collections.abc import Mapping
from dataclasses import dataclass

from app.ai.base import AIError, Provider
from app.ai.model_rule import ModelRule
from app.usage.pricing import Price, current_models, is_retired

# Copie de app/cloud/catalog.MODELS (évite d'importer le cloud ici) ; un test les compare.
GPU_MODELS = (
    "openai/gpt-oss-20b",
    "mistralai/Mistral-Small-3.2-24B-Instruct-2506",
    "Qwen/Qwen3-30B-A3B-Instruct-2507",
    "Qwen/Qwen3-32B",
    "openai/gpt-oss-120b",
    "Qwen/Qwen3-235B-A22B-Instruct-2507-FP8",
    "deepseek-ai/DeepSeek-V3.1",
    "Qwen/Qwen3.5-397B-A17B",
)


@dataclass(frozen=True)
class Kind:
    name: str
    label: str
    # Secret : "required", "optional" (jeton d'un tunnel, par exemple).
    secret: str
    secret_label: str
    # Libellé de l'adresse si l'utilisateur la saisit ; None : adresse fixe (default_url).
    url_label: str | None
    default_url: str | None
    # Modèle proposé ("" : à saisir).
    default_model: str
    help_url: str | None
    admin_only: bool = False
    hint: str = ""
    # Modèles connus, proposés à la saisie (vérifiés le 2026-12-18 dans la doc de chaque
    # fournisseur). La liste à jour se demande au fournisseur (routes : …/models).
    models: tuple[str, ...] = ()


KINDS: tuple[Kind, ...] = (
    Kind(
        "claude_subscription",
        "Claude (ton abonnement)",
        "required",
        "Token d'abonnement",
        None,
        None,
        "claude-sonnet-5-5",
        "https://code.claude.com/docs/en/authentication",
        admin_only=True,
        models=("claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5", "claude-fable-5-2"),
        hint="Sortie de « claude setup-token ». Réservé au propriétaire du serveur (règles "
        "d'Anthropic) ; consomme le crédit Agent SDK mensuel de l'abonnement.",
    ),
    Kind(
        "anthropic",
        "Claude (clé API Anthropic)",
        "required",
        "Clé API",
        None,
        None,
        "claude-sonnet-5-5",
        "https://platform.claude.com/settings/keys",
        models=("claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5", "claude-fable-5-2"),
    ),
    Kind(
        "gemini",
        "Gemini",
        "required",
        "Clé API",
        None,
        None,
        "gemini-3.5-flash",
        "https://aistudio.google.com/apikey",
        hint="Offre gratuite possible (quota limité).",
        models=(
            # Remplace gemini-4-argon depuis le 2026-12-15 (même prix).
            "gemini-4-carbon",
            "gemini-3.8-flash",
            "gemini-3.6-flash",
            "gemini-3.5-flash-lite",
            "gemini-3.1-flash-lite",
            "gemini-3.1-pro-preview",
        ),
    ),
    Kind(
        "openai",
        "OpenAI",
        "required",
        "Clé API",
        None,
        "https://api.openai.com/v1",
        "gpt-6.2-sol",
        "https://platform.openai.com/api-keys",
        models=("gpt-6.3-astra", "gpt-6.2-sol", "gpt-6-luna"),
    ),
    Kind(
        "mistral",
        "Mistral",
        "required",
        "Clé API",
        None,
        "https://api.mistral.ai/v1",
        # mistral-medium-latest est marqué obsolète dans la doc de Mistral (2026-12).
        "mistral-large-latest",
        "https://console.mistral.ai/api-keys",
        models=("mistral-large-latest", "mistral-small-latest"),
    ),
    Kind(
        "openrouter",
        "OpenRouter",
        "required",
        "Clé API",
        None,
        "https://openrouter.ai/api/v1",
        "openrouter/auto",
        "https://openrouter.ai/settings/keys",
        hint="Donne accès à de nombreux modèles avec une seule clé.",
        models=("openrouter/auto",),
    ),
    Kind(
        "ovh_ai_endpoints",
        "IA open source (OVH AI Endpoints)",
        "required",
        "Jeton d'accès",
        None,
        "https://oai.endpoints.kepler.ai.cloud.ovh.net/v1",
        "gpt-oss-120b",
        "https://www.ovhcloud.com/fr/public-cloud/ai-endpoints/catalog/",
        hint="Gros modèles open source hébergés par OVH en Europe, payés au jeton (GPU-01). "
        "Jeton à créer dans l'espace client OVH (Public Cloud > AI Endpoints).",
        # Catalogue relevé le 2026-12-20 ; noms sensibles à la casse.
        models=(
            "gpt-oss-120b",
            "Qwen3.5-397B-A17B",
            "DeepSeek-V4.1-Flash-1017",
            "qwen3.6-35b-a3b",
            "gpt-oss-20b",
            "Mistral-Small-3.2-24B-Instruct-2506",
        ),
    ),
    Kind(
        "ovh_gpu",
        "Grand modèle open source sur GPU OVH",
        "optional",
        "",
        None,
        None,
        "openai/gpt-oss-120b",
        "https://huggingface.co/models?pipeline_tag=text-generation",
        admin_only=True,
        hint="Le modèle tourne sur une instance GPU d'OVH louée à l'heure (GPU-03), que tu "
        "lances d'ici quand tu veux l'utiliser (une IA ne la lance jamais elle-même). Réservé "
        "à l'administrateur tant que le paiement n'existe pas.",
        # Dépôts Hugging Face du catalogue (app/cloud/catalog.py) ; un autre dépôt est accepté.
        models=GPU_MODELS,
    ),
    Kind(
        "ollama",
        "Ollama (ton ordinateur, via un tunnel)",
        "optional",
        "Jeton du tunnel (facultatif)",
        "Adresse du tunnel",
        None,
        "",
        "https://docs.ollama.com/api",
        hint="Adresse publique en https de ton Ollama (tunnel Cloudflare, ngrok…). Le jeton "
        "facultatif est envoyé en « Authorization: Bearer ».",
    ),
    Kind(
        "openai_compatible",
        "Autre service compatible OpenAI",
        "optional",
        "Clé API (facultative)",
        "Adresse de l'API (se termine souvent par /v1)",
        None,
        "",
        None,
        hint="Groq, Together, DeepSeek, LM Studio, vLLM…",
    ),
)

_BY_NAME = {k.name: k for k in KINDS}

# Connexions qu'un compte peut partager avec un ami (sharing.py) : clés API payées à l'usage.
# Jamais l'abonnement Claude (conditions d'Anthropic). Pas Ollama : rien à payer, donc une
# limite en dollars n'arrêterait rien.
SHAREABLE = frozenset(
    {"anthropic", "gemini", "openai", "mistral", "openrouter", "openai_compatible"}
)


# Fournisseur du relevé automatique (usage/catalog.py) dont un type propose les modèles.
_CATALOG = {"claude_subscription": "anthropic"}


def known_models(kind: Kind) -> list[str]:
    """Modèles à proposer sans interroger le fournisseur : ceux conseillés (sauf ceux retirés
    depuis), puis ceux du dernier relevé automatique."""
    found = current_models(_CATALOG.get(kind.name, kind.name))
    return list(dict.fromkeys([*(m for m in kind.models if not is_retired(m)), *found]))


def kinds_for(is_admin: bool) -> list[Kind]:
    return [k for k in KINDS if is_admin or not k.admin_only]


def get_kind(name: str, is_admin: bool) -> Kind | None:
    kind = _BY_NAME.get(name)
    if kind is None or (kind.admin_only and not is_admin):
        return None
    return kind


@dataclass(frozen=True)
class AIContext:
    """Contenu écrit à plusieurs (pool.py) : « room » ou « course », et son identifiant."""

    kind: str
    id: int


@dataclass(frozen=True)
class SharedBy:
    """À qui appartient une connexion prêtée, qui s'en sert, et à quel titre : un partage entre
    amis (`share_id`) ou un contenu écrit à plusieurs (`context`)."""

    owner_id: int
    owner: str
    owner_is_admin: bool
    # Compte qui a lancé la demande (peut être le propriétaire, dans un contenu à plusieurs).
    used_by_id: int
    # Tarifs saisis par le propriétaire : la limite se compte à son tarif.
    prices: Mapping[str, Price]
    share_id: int | None = None
    paused: bool = False
    context: AIContext | None = None
    # Modèles que le propriétaire permet.
    rule: ModelRule = ModelRule()
    # Contenu à plusieurs : compte dont c'est le tour (l'IA est à lui, ou un ami la lui prête),
    # et compte qui a lancé la demande.
    contributor_id: int | None = None
    launcher_id: int | None = None

    @property
    def lent(self) -> bool:
        return self.owner_id != self.used_by_id


@dataclass(frozen=True)
class Connection:
    """Connexion d'un compte, secret déchiffré (None si absent ou illisible)."""

    kind: str
    model: str
    base_url: str | None
    secret: str | None
    # Connexion d'un autre compte, partagée avec celui-ci.
    shared: SharedBy | None = None

    @property
    def kind_label(self) -> str:
        kind = _BY_NAME.get(self.kind)
        return kind.label if kind else self.kind

    def is_complete(self, is_admin: bool) -> bool:
        kind = get_kind(self.kind, is_admin)
        if kind is None or (self.shared is not None and self.shared.paused):
            return False
        if kind.secret == "required" and not self.secret:
            return False
        if kind.url_label and not self.base_url:
            return False
        return bool(self.model)


def build_provider(conn: Connection, is_admin: bool) -> Provider:
    kind = get_kind(conn.kind, is_admin)
    if kind is None:
        raise AIError(f"Fournisseur inconnu : {conn.kind}")
    if conn.shared is not None:
        # Un abonnement ne sert qu'à ce que son titulaire lance lui-même.
        if conn.shared.lent and kind.name not in SHAREABLE:
            raise AIError(f"{kind.label} : cette connexion ne se partage pas.")
        if conn.shared.paused:
            raise AIError(f"{conn.shared.owner} a mis en pause le partage de cette IA.")
        # L'adresse vient du propriétaire (l'invité ne peut pas la changer) : ses droits.
        is_admin = conn.shared.owner_is_admin
    if not conn.is_complete(is_admin):
        raise AIError(f"{kind.label} : configuration incomplète, à compléter dans Réglages.")
    if kind.name == "anthropic" and conn.shared is not None:
        from app.ai.anthropic_api import AnthropicApiProvider

        return AnthropicApiProvider(conn.model, conn.secret or "")
    if kind.name in ("claude_subscription", "anthropic"):
        from app.ai.claude import ClaudeProvider

        if kind.name == "claude_subscription":
            return ClaudeProvider(conn.model, oauth_token=conn.secret)
        return ClaudeProvider(conn.model, api_key=conn.secret)
    if kind.name == "gemini":
        from app.ai.gemini import GeminiProvider

        return GeminiProvider(conn.secret or "", conn.model)

    from app.ai.http import OllamaProvider, OpenAICompatibleProvider

    if kind.name == "ovh_gpu":
        # Adresse et clé de la session en cours (remplies par les routes) ; sinon arrêtée.
        if not conn.base_url or not conn.secret:
            raise AIError(
                "Session GPU arrêtée : démarre-la dans Réglages > IA avant de l'utiliser."
            )
        return OpenAICompatibleProvider(
            kind.label, conn.base_url, conn.model, conn.secret, public_only=True
        )
    url = conn.base_url or kind.default_url or ""
    # Adresse saisie par un utilisateur : jamais vers le réseau interne du serveur.
    # L'administrateur peut viser sa machine ou son réseau local.
    public_only = kind.url_label is not None and not is_admin
    if kind.name == "ollama":
        return OllamaProvider(url, conn.model, conn.secret, public_only=public_only)
    return OpenAICompatibleProvider(
        kind.label, url, conn.model, conn.secret, public_only=public_only
    )


async def list_models(conn: Connection, is_admin: bool) -> list[str]:
    """Modèles proposés par le fournisseur de cette connexion (appel réel) ; AIError si le
    fournisseur ne donne pas de liste ou refuse la clé."""
    provider = build_provider(conn, is_admin)
    lister = getattr(provider, "list_models", None)
    if lister is None:
        raise AIError("Ce fournisseur ne donne pas la liste de ses modèles.")
    names: list[str] = await lister()
    return names
