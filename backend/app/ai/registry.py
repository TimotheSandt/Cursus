"""Choix du fournisseur d'IA selon la configuration et les réglages."""

from dataclasses import dataclass

from app.ai.base import AIError, Provider
from app.config import Settings


@dataclass(frozen=True)
class ProviderInfo:
    name: str
    label: str
    configured: bool
    model: str


def list_providers(settings: Settings) -> list[ProviderInfo]:
    return [
        ProviderInfo(
            "claude",
            "Claude (abonnement)",
            bool(settings.claude_code_oauth_token),
            settings.claude_model,
        ),
        ProviderInfo("gemini", "Gemini", bool(settings.gemini_api_key), settings.gemini_model),
    ]


def build_provider(name: str, settings: Settings) -> Provider:
    if name == "claude":
        if not settings.claude_code_oauth_token:
            raise AIError("Claude n'est pas configuré : CLAUDE_CODE_OAUTH_TOKEN manquant.")
        from app.ai.claude import ClaudeProvider

        return ClaudeProvider(settings.claude_code_oauth_token, settings.claude_model)
    if name == "gemini":
        if not settings.gemini_api_key:
            raise AIError("Gemini n'est pas configuré : GEMINI_API_KEY manquant.")
        from app.ai.gemini import GeminiProvider

        return GeminiProvider(settings.gemini_api_key, settings.gemini_model)
    raise AIError(f"Fournisseur inconnu : {name}")
