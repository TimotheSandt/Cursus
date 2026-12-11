"""Configuration lue depuis l'environnement (fichier .env en local)."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://cursus:cursus@localhost:5432/cursus"
    cors_origins: list[str] = ["http://localhost:3000"]

    # Comptes. SECRET_KEY chiffre les clés d'IA des utilisateurs (clé Fernet : 32 octets en
    # base64 url ; deploy/install.sh la génère). Sans elle, impossible d'enregistrer une clé.
    secret_key: str | None = None
    # Cookie de session « Secure » (HTTPS seulement) : true en production.
    cookie_secure: bool = False
    session_days: int = 30
    allow_registration: bool = True
    # Compte administrateur (propriétaire du serveur) ; vide : le premier compte créé.
    admin_email: str | None = None

    # Fournisseur du serveur proposé par défaut à l'administrateur.
    default_ai_provider: str = "claude"

    # Clés du serveur, réservées à l'administrateur. Le token d'abonnement Claude
    # (`claude setup-token`) n'est autorisé que pour l'usage personnel de son titulaire.
    claude_code_oauth_token: str | None = None
    claude_model: str = "claude-sonnet-5-5"

    gemini_api_key: str | None = None
    gemini_model: str = "gemini-3.5-flash"


@lru_cache
def get_settings() -> Settings:
    return Settings()
