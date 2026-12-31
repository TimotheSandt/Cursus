"""Configuration lue depuis l'environnement (fichier .env en local)."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://cursus:cursus@localhost:5433/cursus"
    cors_origins: list[str] = ["http://localhost:3000"]

    # Adresse publique de l'API pour les apps d'IA (connecteur, voir app/claude_app). Vide : celle
    # du site (1re origine de CORS_ORIGINS), juste en production ; à donner en développement, où
    # l'API a son propre port (http://localhost:8000).
    public_api_url: str | None = None

    # Comptes. SECRET_KEY chiffre les clés d'IA des utilisateurs (clé Fernet : 32 octets en
    # base64 url ; deploy/install.sh la génère). Sans elle, impossible d'enregistrer une clé.
    secret_key: str | None = None
    # Cookie de session « Secure » (HTTPS seulement) : true en production.
    cookie_secure: bool = False
    session_days: int = 30
    allow_registration: bool = True
    # Compte administrateur (propriétaire du serveur) ; vide : le premier compte créé.
    admin_email: str | None = None

    # Recherche de papiers : clé Semantic Scholar facultative (quota propre ; sans elle, quota
    # partagé). Ce n'est pas une clé d'IA.
    semantic_scholar_api_key: str | None = None
    # Images de Wikimedia Commons : contact (adresse ou page) ajouté au User-Agent, comme le
    # demande Wikimedia ; sans lui, les requêtes sont plus vite limitées (erreurs 429).
    commons_contact: str | None = None

    # Tarifs des IA relevés automatiquement (app/usage/catalog.py). Vide : pas de relevé, les
    # tarifs intégrés servent.
    ai_prices_url: str = "https://raw.githubusercontent.com/BerriAI/litellm/main/model_prices_and_context_window.json"

    # Fournisseurs d'IA : configurés par chaque compte dans Réglages (table ai_connections),
    # jamais ici.


@lru_cache
def get_settings() -> Settings:
    return Settings()
