"""Chiffrement des clés d'IA des utilisateurs (Fernet : AES-128-CBC + HMAC-SHA256)."""

from cryptography.fernet import Fernet, InvalidToken


class KeyStoreError(Exception):
    """Chiffrement impossible (SECRET_KEY absente ou invalide) ou clé illisible."""


def _fernet(secret_key: str | None) -> Fernet:
    if not secret_key:
        raise KeyStoreError("SECRET_KEY manquante côté serveur : impossible de garder une clé.")
    try:
        return Fernet(secret_key.encode())
    except ValueError as exc:
        raise KeyStoreError("SECRET_KEY invalide (32 octets en base64 url attendus).") from exc


def encrypt(secret_key: str | None, value: str) -> str:
    return _fernet(secret_key).encrypt(value.encode()).decode()


def decrypt(secret_key: str | None, value: str) -> str:
    try:
        return _fernet(secret_key).decrypt(value.encode()).decode()
    except InvalidToken as exc:
        raise KeyStoreError("Clé enregistrée illisible (SECRET_KEY changée ?).") from exc
