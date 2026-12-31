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

    # Instances OVH jetables pour les scripts de l'IA (INS-*), réservées à l'administrateur.
    # off : désactivé ; fake : simulation sans OVH (staging, tests) ; ovh : vraies instances.
    cloud_provider: str = "off"
    ovh_endpoint: str = "https://api.eu.ovhcloud.com/1.0"
    ovh_application_key: str | None = None
    ovh_application_secret: str | None = None
    ovh_consumer_key: str | None = None
    ovh_project_id: str | None = None
    ovh_region: str = "GRA11"
    ovh_flavor_id: str | None = None
    ovh_image_id: str | None = None
    # Prix horaire HT de la gamme choisie (b3-8 : 0,0512 € le 2026-12-20).
    ovh_flavor_eur_per_hour: float = 0.0512
    # Object Storage S3 d'OVH (conteneur dédié, style chemin).
    s3_endpoint: str | None = None
    s3_region: str = "gra"
    s3_bucket: str | None = None
    s3_access_key: str | None = None
    s3_secret_key: str | None = None
    # Session GPU réservée (GPU-02) : gamme et image (pilotes NVIDIA présents), prix HT
    # (h100-380 : 2,80 € le 2026-12-20), durée maximale, jeton Hugging Face facultatif.
    ovh_gpu_image_id: str | None = None
    gpu_max_hours: int = 3
    hf_token: str | None = None
    # Plafonds : dépense du mois (€ HT), durée d'un script, instances en même temps.
    cloud_monthly_cap_eur: float = 5.0
    cloud_max_minutes: int = 15
    cloud_max_running: int = 2


@lru_cache
def get_settings() -> Settings:
    return Settings()
