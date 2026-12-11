"""Configuration lue depuis l'environnement (fichier .env en local)."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://cursus:cursus@localhost:5432/cursus"
    cors_origins: list[str] = ["http://localhost:3000"]

    # Fournisseur utilisé tant qu'aucun choix n'est enregistré dans les réglages.
    default_ai_provider: str = "claude"

    # Claude via l'abonnement (token `claude setup-token`). Usage personnel uniquement.
    claude_code_oauth_token: str | None = None
    claude_model: str = "claude-sonnet-5-5"

    gemini_api_key: str | None = None
    gemini_model: str = "gemini-3.5-flash"


@lru_cache
def get_settings() -> Settings:
    return Settings()
