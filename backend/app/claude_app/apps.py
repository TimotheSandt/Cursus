"""Applications d'IA admises par le connecteur : Claude, Codex, Gemini, Mistral… ou une autre.

Une app s'enregistre toute seule (RFC 7591). Rien n'est gardé en base : son `client_id` contient
son nom et l'empreinte de ses adresses de retour, signés par le serveur. Le nom qu'elle se donne ne
prouve rien. Ce qui dit à l'élève à qui il donne l'accès, c'est l'adresse de retour (`identify`) :
celle d'une app connue, son propre ordinateur, ou un autre site, montré comme tel.
"""

import base64
import binascii
import hashlib
import hmac
import json
import re
import secrets
from dataclasses import dataclass
from typing import Literal
from urllib.parse import urlsplit

from app.config import Settings

# Claude d'avant l'ouverture aux autres apps : numéro fixe, ou adresse de sa fiche publique.
LEGACY_ID = "claude"
LEGACY_CIMD_PREFIX = "https://claude.ai/"
CLAUDE_CALLBACKS = frozenset(
    {"https://claude.ai/api/mcp/auth_callback", "https://claude.com/api/mcp/auth_callback"}
)
CLAUDE = "App Claude"
CLAUDE_CODE = "Claude Code"

# Adresses de retour des apps connues (vérifiées le 2026-12-30, voir docs/QUESTIONS.md Q43).
KNOWN: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"https://claude\.(ai|com)/api/mcp/auth_callback"), CLAUDE),
    (
        re.compile(
            r"https://chatgpt\.com/connector(_platform_oauth_redirect|/oauth/[A-Za-z0-9_-]+)"
        ),
        "ChatGPT",
    ),
    # D'autres services que Gemini reviennent par ce domaine : seul ce préfixe est à lui.
    (
        re.compile(
            r"https://oauth-redirect(-sandbox|-test)?\.googleusercontent\.com"
            r"/[ar]/user_bound_custom-mcp-[A-Za-z0-9_-]+"
        ),
        "Gemini",
    ),
    (re.compile(r"https://antigravity\.google/oauth-callback"), "Antigravity"),
    (
        re.compile(r"https://callback\.mistral\.ai/v1/integrations_auth/oauth2_callback"),
        "Mistral",
    ),
    (re.compile(r"cursor://anysphere\.cursor-mcp/oauth/callback"), "Cursor"),
    (re.compile(r"https://www\.cursor\.com/agents/mcp/oauth/callback"), "Cursor"),
    (re.compile(r"https://vscode\.dev/redirect"), "VS Code"),
)
# Noms lisibles des programmes qui reviennent sur l'ordinateur de l'élève.
PROGRAMS = (
    ("claude code", CLAUDE_CODE),
    ("codex", "Codex"),
    ("gemini cli", "Gemini CLI"),
    ("antigravity", "Antigravity"),
    ("vibe", "Mistral Vibe"),
    ("cursor", "Cursor"),
    ("visual studio code", "VS Code"),
)
# Sans SECRET_KEY (développement), les enregistrements ne valent que jusqu'au redémarrage.
_NO_KEY = secrets.token_hex()
MAX_URI = 500
MAX_URIS = 10
MAX_NAME = 40

Kind = Literal["known", "computer", "site"]


@dataclass(frozen=True)
class AppInfo:
    """Qui recevra l'accès. `name` : nom sûr d'une app connue ; nom que se donne un programme de
    l'ordinateur ; adresse du site sinon."""

    kind: Kind
    name: str
    # Nom que l'app se donne, à montrer comme tel.
    claims: str | None = None


@dataclass(frozen=True)
class Client:
    name: str | None
    # None : Claude d'avant, dont les adresses sont fixes.
    redirects: tuple[str, ...] | None
    # L'app a demandé un secret (elle le renvoie avec ses demandes de jeton).
    has_secret: bool = False


def is_loopback(redirect_uri: str) -> bool:
    """Retour sur la machine de l'élève, port et chemin libres (RFC 8252)."""
    try:
        url = urlsplit(redirect_uri)
        _ = url.port
    except ValueError:
        return False
    return url.scheme == "http" and url.hostname in ("localhost", "127.0.0.1", "::1")


def redirect_ok(redirect_uri: str) -> bool:
    """Adresse où un code peut partir : https, l'ordinateur de l'élève, ou une app connue. Jamais
    un autre protocole (`javascript:`…) : le navigateur de l'élève y sera envoyé."""
    if len(redirect_uri) > MAX_URI or not re.fullmatch(r"[!-~]+", redirect_uri):
        return False
    if any(c in redirect_uri for c in '\\#"<>`'):
        return False
    if any(pattern.fullmatch(redirect_uri) for pattern, _ in KNOWN):
        return True
    try:
        url = urlsplit(redirect_uri)
        _ = url.port
    except ValueError:
        return False
    if "@" in url.netloc:
        return False
    return is_loopback(redirect_uri) or (
        url.scheme == "https" and "." in (url.hostname or "") and not url.netloc.endswith(".")
    )


def _print(redirect_uri: str) -> str:
    """Empreinte d'une adresse de retour ; le port d'un programme local change à chaque fois."""
    if is_loopback(redirect_uri):
        url = urlsplit(redirect_uri)
        redirect_uri = f"http://{url.hostname}{url.path}?{url.query}"
    return _b64(hashlib.sha256(redirect_uri.encode()).digest()[:15])


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def _mac(settings: Settings, use: str, text: str) -> str:
    digest = hmac.new(
        (settings.secret_key or _NO_KEY).encode(), f"connecteur:{use}:{text}".encode(), "sha256"
    )
    return _b64(digest.digest()[:24])


def _clean(name: str | None) -> str | None:
    """Nom que l'app se donne, sans caractère de contrôle ni invisible."""
    text = "".join(c if c.isprintable() else " " for c in name or "")
    return " ".join(text.split())[:MAX_NAME].strip() or None


def register(
    settings: Settings, name: str | None, redirect_uris: list[str], secret: bool
) -> tuple[str, str | None]:
    """`client_id` signé de cette app, et son secret si elle en veut un."""
    data = {"n": _clean(name), "r": [_print(u) for u in redirect_uris], "s": int(secret)}
    body = _b64(json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode())
    client_id = f"{body}.{_mac(settings, 'app', body)}"
    return client_id, client_secret(settings, client_id) if secret else None


def client_secret(settings: Settings, client_id: str) -> str:
    return _mac(settings, "secret", client_id)


def client_of(settings: Settings, client_id: str) -> Client | None:
    """App désignée par ce `client_id` ; None s'il ne vient pas d'ici."""
    if client_id == LEGACY_ID or client_id.startswith(LEGACY_CIMD_PREFIX):
        return Client(None, None)
    body, _, mac = client_id.partition(".")
    if not mac.isascii() or not hmac.compare_digest(mac, _mac(settings, "app", body)):
        return None
    try:
        data = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
    except (ValueError, binascii.Error):
        return None
    return Client(data["n"], tuple(data["r"]), bool(data["s"]))


def identify(settings: Settings, client_id: str, redirect_uri: str) -> AppInfo | None:
    """À qui irait l'accès ; None si cette app n'a pas annoncé cette adresse de retour."""
    client = client_of(settings, client_id)
    if client is None or not redirect_ok(redirect_uri):
        return None
    if client.redirects is None:
        if redirect_uri in CLAUDE_CALLBACKS:
            return AppInfo("known", CLAUDE)
        if is_loopback(redirect_uri) and urlsplit(redirect_uri).path == "/callback":
            return AppInfo("computer", CLAUDE_CODE)
        return None
    if _print(redirect_uri) not in client.redirects:
        return None
    for pattern, name in KNOWN:
        if pattern.fullmatch(redirect_uri):
            return AppInfo("known", name)
    if is_loopback(redirect_uri):
        said = client.name or "Programme de ton ordinateur"
        name = next((n for word, n in PROGRAMS if word in said.lower()), said)
        return AppInfo("computer", name)
    return AppInfo("site", urlsplit(redirect_uri).netloc.lower(), client.name)


def short(name: str) -> str:
    """Nom de l'app dans une phrase : « Claude écrit ton cours »."""
    return "Claude" if name in (CLAUDE, CLAUDE_CODE) else name
