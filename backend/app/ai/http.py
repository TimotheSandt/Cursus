"""Fournisseurs joints en HTTP : API compatibles OpenAI (OpenAI, Mistral, OpenRouter, Groq,
LM Studio…) et Ollama (API native, sortie structurée par schéma JSON).

Une adresse saisie par un utilisateur pourrait viser le réseau interne du serveur (base de
données, services de l'hébergeur) : avec `public_only`, l'adresse doit être en https et ne
résoudre que vers des IP publiques, et les redirections ne sont pas suivies.
"""

import asyncio
import ipaddress
import json
import re
import socket
from typing import Any
from urllib.parse import urlsplit

import httpx2

from app.ai.base import AIError

# La génération d'une leçon peut prendre plusieurs minutes (modèle local, notamment).
_TIMEOUT = httpx2.Timeout(600.0, connect=15.0)
_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$")


def check_url_format(url: str, *, public_only: bool) -> str:
    """Adresse nettoyée (sans « / » final) ; ValueError si elle est inutilisable."""
    url = url.strip().rstrip("/")
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ValueError("Adresse invalide : elle doit commencer par https://")
    if public_only and parts.scheme != "https":
        raise ValueError("L'adresse doit être en https://")
    if parts.username or parts.password or parts.query or parts.fragment:
        raise ValueError("L'adresse ne doit contenir ni identifiants, ni paramètres")
    return url


async def ensure_public(url: str) -> None:
    """Refuse une adresse qui résout vers une IP privée, locale ou réservée."""
    host = urlsplit(url).hostname or ""
    try:
        infos = await asyncio.get_running_loop().getaddrinfo(host, None, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise AIError(f"Adresse introuvable : {host}") from exc
    for info in infos:
        address = ipaddress.ip_address(info[4][0])
        if not address.is_global:
            raise AIError(f"Adresse refusée : {host} pointe vers un réseau privé ou local.")


def _detail(response: httpx2.Response) -> str:
    try:
        body: Any = response.json()
        if isinstance(body, dict):
            error = body.get("error", body)
            if isinstance(error, dict):
                error = error.get("message", error)
            return str(error)[:300]
    except ValueError:
        pass
    return response.text[:300]


def _parse_json(label: str, text: str | None) -> Any:
    if not text:
        raise AIError(f"{label} : réponse vide")
    try:
        return json.loads(_FENCE.sub("", text.strip()))
    except json.JSONDecodeError as exc:
        raise AIError(f"{label} : JSON illisible ({exc})") from exc


class _HttpProvider:
    name = "http"
    # Remplaçable dans les tests (httpx2.MockTransport).
    transport: httpx2.AsyncBaseTransport | None = None

    def __init__(
        self, label: str, base_url: str, model: str, token: str | None, *, public_only: bool
    ) -> None:
        self._label = label
        self._model = model
        self._public_only = public_only
        try:
            self._base = check_url_format(base_url, public_only=public_only)
        except ValueError as exc:
            raise AIError(f"{label} : {exc}") from exc
        self._headers = {"Authorization": f"Bearer {token}"} if token else {}

    async def _post(self, path: str, payload: dict[str, Any]) -> httpx2.Response:
        if self._public_only:
            await ensure_public(self._base)
        try:
            async with httpx2.AsyncClient(
                timeout=_TIMEOUT, follow_redirects=False, transport=self.transport
            ) as client:
                return await client.post(self._base + path, json=payload, headers=self._headers)
        except httpx2.HTTPError as exc:
            raise AIError(f"{self._label} : échec de l'appel ({exc})") from exc

    def _fail(self, response: httpx2.Response) -> AIError:
        if response.status_code in (401, 403):
            return AIError(f"{self._label} : clé refusée ({response.status_code})")
        if response.is_redirect:
            return AIError(f"{self._label} : l'adresse redirige ailleurs, indique l'adresse finale")
        return AIError(f"{self._label} : erreur {response.status_code} ({_detail(response)})")


class OpenAICompatibleProvider(_HttpProvider):
    """POST {base}/chat/completions avec une sortie au format d'un schéma JSON."""

    name = "openai_compatible"

    async def complete_json(self, system: str, prompt: str, schema: dict[str, Any]) -> Any:
        messages = [{"role": "system", "content": system}, {"role": "user", "content": prompt}]
        payload: dict[str, Any] = {
            "model": self._model,
            "messages": messages,
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": "reponse", "schema": schema, "strict": False},
            },
        }
        response = await self._post("/chat/completions", payload)
        if response.status_code in (400, 422):
            # Service sans « json_schema » : mode JSON simple, schéma donné dans la consigne.
            schema_text = json.dumps(schema, ensure_ascii=False)
            payload["messages"] = [
                {
                    "role": "system",
                    "content": f"{system}\n\nRéponds uniquement par un objet JSON qui respecte "
                    f"ce schéma :\n{schema_text}",
                },
                messages[1],
            ]
            payload["response_format"] = {"type": "json_object"}
            response = await self._post("/chat/completions", payload)
        if response.status_code != 200:
            raise self._fail(response)
        try:
            content = response.json()["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise AIError(f"{self._label} : réponse inattendue") from exc
        return _parse_json(self._label, content)


class OllamaProvider(_HttpProvider):
    """API native d'Ollama : POST {base}/api/chat avec « format » = schéma JSON."""

    name = "ollama"

    def __init__(self, base_url: str, model: str, token: str | None, *, public_only: bool) -> None:
        # Adresse donnée avec /v1 (API compatible OpenAI) : on revient à la racine.
        base = re.sub(r"/v1/?$", "", base_url.strip().rstrip("/"))
        super().__init__("Ollama", base, model, token, public_only=public_only)

    async def complete_json(self, system: str, prompt: str, schema: dict[str, Any]) -> Any:
        payload = {
            "model": self._model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
            "format": schema,
            "stream": False,
        }
        response = await self._post("/api/chat", payload)
        if response.status_code == 404 and "model" in _detail(response).lower():
            raise AIError(f"Ollama : modèle « {self._model} » absent (ollama pull {self._model})")
        if response.status_code != 200:
            raise self._fail(response)
        try:
            content = response.json()["message"]["content"]
        except (ValueError, KeyError, TypeError) as exc:
            raise AIError("Ollama : réponse inattendue") from exc
        return _parse_json("Ollama", content)
