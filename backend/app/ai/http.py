"""Fournisseurs joints en HTTP : API compatibles OpenAI (OpenAI, Mistral, OpenRouter, Groq,
LM Studio…) et Ollama (API native, sortie structurée par schéma JSON).

Une adresse saisie par un utilisateur pourrait viser le réseau interne du serveur (base de
données, services de l'hébergeur) : avec `public_only`, l'adresse doit être en https et ne
résoudre que vers des IP publiques ; la connexion se fait à l'IP vérifiée, les redirections ne
sont pas suivies et le corps des réponses d'erreur n'est pas renvoyé à l'utilisateur.
"""

import asyncio
import ipaddress
import json
import re
import socket
from collections.abc import Sequence
from typing import Any
from urllib.parse import urlsplit

import httpx2

from app.ai.base import AIError, Image
from app.usage import meter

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


def _is_public(raw: str) -> bool:
    try:
        address = ipaddress.ip_address(raw.split("%")[0])  # « %eth0 » : zone d'une IPv6 locale
    except ValueError:
        return False
    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped:
        address = address.ipv4_mapped
    return address.is_global


async def resolve_public(url: str) -> str:
    """IP publique à laquelle se connecter pour cette adresse ; AIError si le nom résout vers
    une IP privée, locale ou réservée. La connexion se fait ensuite à CETTE IP, pour qu'un nom
    ne puisse pas changer d'IP entre la vérification et l'appel (« DNS rebinding »)."""
    host = urlsplit(url).hostname or ""
    try:
        infos = await asyncio.get_running_loop().getaddrinfo(host, None, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise AIError(f"Adresse introuvable : {host}") from exc
    addresses = [str(info[4][0]) for info in infos]
    if not addresses or not all(_is_public(a) for a in addresses):
        raise AIError(f"Adresse refusée : {host} pointe vers un réseau privé ou local.")
    return addresses[0].split("%")[0]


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
    timeout: httpx2.Timeout = _TIMEOUT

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
        return await self._send("POST", path, payload)

    async def _send(
        self, method: str, path: str, payload: dict[str, Any] | None = None
    ) -> httpx2.Response:
        url = httpx2.URL(self._base + path)
        headers = dict(self._headers)
        extensions: dict[str, Any] = {}
        if self._public_only:
            ip = await resolve_public(self._base)
            # Connexion à l'IP vérifiée ; Host et SNI (certificat) gardent le nom d'origine.
            headers["Host"] = url.netloc.decode("ascii")
            extensions["sni_hostname"] = url.host
            url = url.copy_with(host=ip)
        try:
            async with httpx2.AsyncClient(
                timeout=self.timeout, follow_redirects=False, transport=self.transport
            ) as client:
                request = client.build_request(
                    method, url, json=payload, headers=headers, extensions=extensions
                )
                return await client.send(request)
        except httpx2.HTTPError as exc:
            reason = type(exc).__name__ if self._public_only else str(exc) or type(exc).__name__
            raise AIError(f"{self._label} : échec de l'appel ({reason})") from exc

    async def _get_json(self, path: str) -> Any:
        """GET qui renvoie le JSON de la réponse (pour la liste des modèles)."""
        response = await self._send("GET", path)
        if response.status_code != 200:
            raise self._fail(response)
        try:
            return response.json()
        except ValueError as exc:
            raise AIError(f"{self._label} : réponse inattendue") from exc

    def _fail(self, response: httpx2.Response) -> AIError:
        if response.status_code in (401, 403):
            return AIError(f"{self._label} : clé refusée ({response.status_code})")
        if response.is_redirect:
            return AIError(f"{self._label} : l'adresse redirige ailleurs, indique l'adresse finale")
        if self._public_only:
            # Adresse saisie par un utilisateur : rien du corps de la réponse ne lui revient.
            return AIError(f"{self._label} : erreur {response.status_code}")
        return AIError(f"{self._label} : erreur {response.status_code} ({_detail(response)})")


class OpenAICompatibleProvider(_HttpProvider):
    """POST {base}/chat/completions avec une sortie au format d'un schéma JSON."""

    name = "openai_compatible"
    # Selon le modèle : un modèle sans vision refuse l'appel (AIError), l'appelant s'en passe.
    vision = True

    async def list_models(self) -> list[str]:
        """Modèles proposés par le service (GET {base}/models)."""
        body = await self._get_json("/models")
        items = body.get("data") if isinstance(body, dict) else None
        return model_names(items, "id")

    async def complete_json(self, system: str, prompt: str, schema: dict[str, Any]) -> Any:
        return await self._complete(system, prompt, schema)

    async def complete_json_images(
        self, system: str, prompt: str, schema: dict[str, Any], images: Sequence[Image]
    ) -> Any:
        content: list[dict[str, Any]] = [
            {"type": "image_url", "image_url": {"url": f"data:{i.media_type};base64,{i.b64()}"}}
            for i in images
        ]
        return await self._complete(system, [*content, {"type": "text", "text": prompt}], schema)

    async def _complete(self, system: str, prompt: Any, schema: dict[str, Any]) -> Any:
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
            body = response.json()
            _report_openai(body)
            content = body["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise AIError(f"{self._label} : réponse inattendue") from exc
        return _parse_json(self._label, content)


# Liste de modèles : bornée, pour qu'un service ne puisse pas renvoyer n'importe quoi.
MAX_MODELS = 1000


def model_names(items: Any, key: str) -> list[str]:
    """Noms de modèles d'une liste de dicts ; ignore les entrées mal formées."""
    if not isinstance(items, list):
        return []
    names = {
        item[key]
        for item in items
        if isinstance(item, dict)
        and isinstance(item.get(key), str)
        and re.fullmatch(r"\S{1,200}", item[key])
    }
    return sorted(names)[:MAX_MODELS]


def _int(value: Any) -> int:
    return value if isinstance(value, int) else 0


def _report_openai(body: Any) -> None:
    """Jetons de la réponse (champ « usage ») ; OpenRouter y ajoute le coût réel (« cost »)."""
    usage = body.get("usage") if isinstance(body, dict) else None
    if not isinstance(usage, dict):
        return
    cost = usage.get("cost")
    meter.report(
        _int(usage.get("prompt_tokens")),
        _int(usage.get("completion_tokens")),
        float(cost) if isinstance(cost, int | float) and not isinstance(cost, bool) else None,
    )


class OllamaProvider(_HttpProvider):
    """API native d'Ollama : POST {base}/api/chat avec « format » = schéma JSON."""

    name = "ollama"
    vision = True

    def __init__(self, base_url: str, model: str, token: str | None, *, public_only: bool) -> None:
        # Adresse donnée avec /v1 (API compatible OpenAI) : on revient à la racine.
        base = re.sub(r"/v1/?$", "", base_url.strip().rstrip("/"))
        super().__init__("Ollama", base, model, token, public_only=public_only)

    async def list_models(self) -> list[str]:
        """Modèles installés sur l'Ollama (GET {base}/api/tags)."""
        body = await self._get_json("/api/tags")
        items = body.get("models") if isinstance(body, dict) else None
        return model_names(items, "name")

    async def complete_json(self, system: str, prompt: str, schema: dict[str, Any]) -> Any:
        return await self._complete(system, {"role": "user", "content": prompt}, schema)

    async def complete_json_images(
        self, system: str, prompt: str, schema: dict[str, Any], images: Sequence[Image]
    ) -> Any:
        user = {"role": "user", "content": prompt, "images": [i.b64() for i in images]}
        return await self._complete(system, user, schema)

    async def _complete(self, system: str, user: dict[str, Any], schema: dict[str, Any]) -> Any:
        payload = {
            "model": self._model,
            "messages": [{"role": "system", "content": system}, user],
            "format": schema,
            "stream": False,
        }
        response = await self._post("/api/chat", payload)
        if response.status_code == 404 and "model" in _detail(response).lower():
            raise AIError(f"Ollama : modèle « {self._model} » absent (ollama pull {self._model})")
        if response.status_code != 200:
            raise self._fail(response)
        try:
            body = response.json()
            if isinstance(body, dict):
                meter.report(_int(body.get("prompt_eval_count")), _int(body.get("eval_count")))
            content = body["message"]["content"]
        except (ValueError, KeyError, TypeError) as exc:
            raise AIError("Ollama : réponse inattendue") from exc
        return _parse_json("Ollama", content)
