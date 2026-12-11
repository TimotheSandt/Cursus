import pytest

from app.ai.base import AIError
from app.ai.registry import build_provider
from app.config import Settings


def test_unconfigured_provider_explains_what_is_missing() -> None:
    settings = Settings(claude_code_oauth_token=None, gemini_api_key=None)
    with pytest.raises(AIError, match="CLAUDE_CODE_OAUTH_TOKEN"):
        build_provider("claude", settings)
    with pytest.raises(AIError, match="GEMINI_API_KEY"):
        build_provider("gemini", settings)
    with pytest.raises(AIError, match="inconnu"):
        build_provider("autre", settings)


def test_configured_providers_are_built() -> None:
    settings = Settings(claude_code_oauth_token="t", gemini_api_key="k")
    assert build_provider("claude", settings).name == "claude"
    assert build_provider("gemini", settings).name == "gemini"
