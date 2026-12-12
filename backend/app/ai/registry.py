"""Fournisseurs d'IA disponibles pour un compte, et construction du fournisseur choisi.

- « claude » : abonnement Claude du serveur (token `claude setup-token`). Réservé à
  l'administrateur : les règles d'Anthropic limitent ce token à l'usage personnel de son
  titulaire.
- « anthropic » : Claude avec la clé API Anthropic de l'utilisateur.
- « gemini » : Gemini avec la clé de l'utilisateur ; l'administrateur peut aussi utiliser
  celle du serveur.
"""

from dataclasses import dataclass

from app.ai.base import AIError, Provider
from app.config import Settings


@dataclass(frozen=True)
class UserKeys:
    """Clés d'IA d'un compte, déchiffrées (None si absentes)."""

    anthropic: str | None = None
    gemini: str | None = None


@dataclass(frozen=True)
class ProviderInfo:
    name: str
    label: str
    configured: bool
    model: str
    # Clé que l'utilisateur peut renseigner pour ce fournisseur (None : clé du serveur).
    user_key: str | None


def list_providers(settings: Settings, is_admin: bool, keys: UserKeys) -> list[ProviderInfo]:
    providers = []
    if is_admin:
        providers.append(
            ProviderInfo(
                "claude",
                "Claude (abonnement du serveur)",
                bool(settings.claude_code_oauth_token),
                settings.claude_model,
                None,
            )
        )
    providers.append(
        ProviderInfo(
            "anthropic",
            "Claude (ta clé API Anthropic)",
            bool(keys.anthropic),
            settings.claude_model,
            "anthropic",
        )
    )
    providers.append(
        ProviderInfo(
            "gemini",
            "Gemini (ta clé API)" if not is_admin else "Gemini",
            bool(keys.gemini or (is_admin and settings.gemini_api_key)),
            settings.gemini_model,
            "gemini",
        )
    )
    return providers


def default_provider(settings: Settings, is_admin: bool, keys: UserKeys) -> str:
    """Premier fournisseur utilisable, en préférant celui du réglage du serveur."""
    providers = list_providers(settings, is_admin, keys)
    configured = [p.name for p in providers if p.configured]
    if settings.default_ai_provider in configured:
        return settings.default_ai_provider
    return configured[0] if configured else providers[0].name


def build_provider(name: str, settings: Settings, is_admin: bool, keys: UserKeys) -> Provider:
    if name == "claude":
        if not is_admin:
            raise AIError("L'abonnement Claude du serveur est réservé à son propriétaire.")
        if not settings.claude_code_oauth_token:
            raise AIError("Claude n'est pas configuré : CLAUDE_CODE_OAUTH_TOKEN manquant.")
        from app.ai.claude import ClaudeProvider

        return ClaudeProvider(settings.claude_model, oauth_token=settings.claude_code_oauth_token)
    if name == "anthropic":
        if not keys.anthropic:
            raise AIError("Ajoute ta clé API Anthropic dans Réglages pour utiliser Claude.")
        from app.ai.claude import ClaudeProvider

        return ClaudeProvider(settings.claude_model, api_key=keys.anthropic)
    if name == "gemini":
        key = keys.gemini or (settings.gemini_api_key if is_admin else None)
        if not key:
            raise AIError("Ajoute ta clé API Gemini dans Réglages pour utiliser Gemini.")
        from app.ai.gemini import GeminiProvider

        return GeminiProvider(key, settings.gemini_model)
    raise AIError(f"Fournisseur inconnu : {name}")
