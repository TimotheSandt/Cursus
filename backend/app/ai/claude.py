"""Claude via le Claude Agent SDK.

Deux authentifications :
- token d'abonnement (`claude setup-token`) : usage personnel de son titulaire uniquement
  (règles d'Anthropic), donc proposé au seul administrateur, pour son propre compte ;
- clé API Anthropic : celle du compte qui fait la requête.
"""

import json
import logging
import re
from collections.abc import AsyncIterator, Sequence
from typing import Any

import httpx2
from claude_agent_sdk import ClaudeAgentOptions, ResultMessage, query

from app.ai.base import AIError, Image
from app.usage import meter

logger = logging.getLogger("cursus.ai")

_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$")
# Consigne ajoutée au prompt système : si l'outil de sortie structurée n'est pas utilisé,
# le texte final doit quand même être un JSON exploitable.
JSON_HINT = (
    "\n\nRéponds uniquement par un objet JSON conforme au schéma demandé, "
    "sans texte autour et sans l'envelopper dans une autre clé."
)


def _unwrap(data: Any, schema: dict[str, Any]) -> Any:
    """Retire l'enveloppe {"output": ...} que l'agent ajoute parfois (SDK, issue #571)."""
    props = schema.get("properties", {})
    if (
        isinstance(data, dict)
        and len(data) == 1
        and "output" in data
        and "output" not in props
        and isinstance(data["output"], dict)
    ):
        return data["output"]
    return data


def json_from_text(text: str | None) -> Any:
    """Décode le JSON du texte final : bloc ```json```, ou premier objet {...} trouvé."""
    if not text:
        return None
    cleaned = _FENCE.sub("", text.strip())
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        pass
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start == -1 or end <= start:
        return None
    try:
        return json.loads(cleaned[start : end + 1])
    except json.JSONDecodeError:
        return None


def _describe(result: ResultMessage) -> str:
    """Résumé tronqué de la réponse brute, pour les journaux."""
    raw = (result.result or "")[:500]
    return (
        f"subtype={result.subtype}, tours={result.num_turns}, "
        f"stop={result.stop_reason}, fin={result.terminal_reason}, "
        f"http={result.api_error_status}, erreurs={result.errors}, "
        f"texte={raw!r}"
    )


def _report(result: ResultMessage) -> None:
    """Jetons et coût de l'échange (le SDK donne le coût au tarif de l'API, cache compris)."""
    usage = result.usage or {}

    def count(key: str) -> int:
        value = usage.get(key)
        return value if isinstance(value, int) else 0

    meter.report(
        count("input_tokens")
        + count("cache_creation_input_tokens")
        + count("cache_read_input_tokens"),
        count("output_tokens"),
        result.total_cost_usd,
    )


def _with_images(prompt: str, images: Sequence[Image]) -> AsyncIterator[dict[str, Any]]:
    """Message de l'utilisateur avec ses images (mode « streaming » du SDK)."""

    async def stream() -> AsyncIterator[dict[str, Any]]:
        content: list[dict[str, Any]] = [
            {
                "type": "image",
                "source": {"type": "base64", "media_type": i.media_type, "data": i.b64()},
            }
            for i in images
        ]
        content.append({"type": "text", "text": prompt})
        yield {
            "type": "user",
            "message": {"role": "user", "content": content},
            "parent_tool_use_id": None,
            "session_id": "default",
        }

    return stream()


class ClaudeProvider:
    name = "claude"
    vision = True

    def __init__(
        self, model: str, *, oauth_token: str | None = None, api_key: str | None = None
    ) -> None:
        if bool(oauth_token) == bool(api_key):
            raise ValueError("Donner soit un token d'abonnement, soit une clé API.")
        self._model = model
        self._api_key = api_key
        # Le SDK fusionne os.environ dans l'environnement du processus Claude Code : on vide
        # explicitement l'autre moyen d'authentification pour qu'une clé d'utilisateur ne
        # retombe jamais sur le token du serveur, et inversement.
        self._env = {
            "CLAUDE_CODE_OAUTH_TOKEN": oauth_token or "",
            "ANTHROPIC_API_KEY": api_key or "",
        }

    # Remplaçable dans les tests (httpx2.MockTransport).
    transport: httpx2.AsyncBaseTransport | None = None

    async def list_models(self) -> list[str]:
        """Modèles de l'API Anthropic pour cette clé (pas de liste avec un abonnement)."""
        if not self._api_key:
            raise AIError("Claude : liste des modèles indisponible avec un abonnement.")
        try:
            async with httpx2.AsyncClient(timeout=30.0, transport=self.transport) as client:
                response = await client.get(
                    "https://api.anthropic.com/v1/models",
                    params={"limit": 1000},
                    headers={"x-api-key": self._api_key, "anthropic-version": "2023-06-01"},
                )
        except httpx2.HTTPError as exc:
            raise AIError(f"Claude : échec de l'appel ({type(exc).__name__})") from exc
        if response.status_code in (401, 403):
            raise AIError(f"Claude : clé refusée ({response.status_code})")
        if response.status_code != 200:
            raise AIError(f"Claude : erreur {response.status_code}")
        try:
            body = response.json()
        except ValueError as exc:
            raise AIError("Claude : réponse inattendue") from exc
        from app.ai.http import model_names

        return model_names(body.get("data") if isinstance(body, dict) else None, "id")

    async def _run(
        self,
        system: str,
        prompt: str,
        schema: dict[str, Any] | None,
        images: Sequence[Image] = (),
    ) -> ResultMessage:
        options = ClaudeAgentOptions(
            system_prompt=system,
            model=self._model,
            tools=[],
            setting_sources=[],
            output_format={"type": "json_schema", "schema": schema} if schema else None,
            env=self._env,
        )
        result: ResultMessage | None = None
        try:
            source = _with_images(prompt, images) if images else prompt
            async for message in query(prompt=source, options=options):
                if isinstance(message, ResultMessage):
                    result = message
        except Exception as exc:  # le SDK lève des erreurs variées (processus, réseau, auth)
            raise AIError(f"Claude : échec de l'appel ({exc})") from exc
        if result is None:
            raise AIError("Claude : aucune réponse")
        _report(result)
        return result

    async def complete_json(self, system: str, prompt: str, schema: dict[str, Any]) -> Any:
        return await self._complete(system, prompt, schema, ())

    async def complete_json_images(
        self, system: str, prompt: str, schema: dict[str, Any], images: Sequence[Image]
    ) -> Any:
        return await self._complete(system, prompt, schema, images)

    async def _complete(
        self, system: str, prompt: str, schema: dict[str, Any], images: Sequence[Image]
    ) -> Any:
        # 1) Sortie structurée native (outil StructuredOutput du Claude Code).
        result = await self._run(system + JSON_HINT, prompt, schema, images)
        data = result.structured_output
        if data is None:
            data = json_from_text(result.result)
        if data is not None:
            return _unwrap(data, schema)
        logger.warning("Claude sans sortie structurée : %s", _describe(result))
        if result.api_error_status or (
            result.is_error and not result.subtype.startswith("error_max")
        ):
            raise AIError(f"Claude : erreur ({result.errors or result.result or result.subtype})")

        # 2) Repli : JSON en texte libre, le schéma étant donné dans la consigne.
        #    `generate` valide ensuite la réponse et redemande en cas d'écart.
        fallback_system = (
            f"{system}{JSON_HINT}\n\nSchéma JSON à respecter :\n"
            f"{json.dumps(schema, ensure_ascii=False)}"
        )
        retry = await self._run(fallback_system, prompt, None, images)
        data = json_from_text(retry.result)
        if data is None:
            logger.warning("Claude, repli en texte sans JSON : %s", _describe(retry))
            if retry.is_error:
                raise AIError(f"Claude : erreur ({retry.errors or retry.result or retry.subtype})")
            raise AIError(f"Claude : pas de sortie structurée ({result.subtype})")
        logger.info("Claude : JSON relu dans le texte (repli après %s)", result.subtype)
        return _unwrap(data, schema)
