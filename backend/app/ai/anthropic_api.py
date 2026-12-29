"""Claude par l'API Messages, avec une clé API Anthropic (sans le Claude Agent SDK).

Sert aux connexions partagées avec un ami (voir sharing.py). `ClaudeProvider` lance Claude Code,
et les conditions d'Anthropic interdisent à un produit qui lance Claude Code de payer l'usage de
Claude à la place de ses utilisateurs ; un produit bâti sur l'API n'a pas cette limite.
"""

import json
from collections.abc import Sequence
from typing import Any, cast

import anthropic
from anthropic.types import ImageBlockParam, TextBlockParam

from app.ai.base import AIError, Image
from app.ai.claude import JSON_HINT, json_from_text
from app.usage import meter

# Réflexion comprise (toujours active sur les modèles récents).
MAX_TOKENS = 32_000


class AnthropicApiProvider:
    name = "claude"
    vision = True

    def __init__(self, model: str, api_key: str) -> None:
        self._model = model
        self._key = api_key

    # Remplaçable dans les tests (client branché sur un faux serveur).
    http_client: anthropic.DefaultAsyncHttpxClient | None = None

    def _client(self) -> anthropic.AsyncAnthropic:
        # Adresse fixée : la clé d'un compte ne suit jamais un ANTHROPIC_BASE_URL du serveur.
        return anthropic.AsyncAnthropic(
            api_key=self._key, base_url="https://api.anthropic.com", http_client=self.http_client
        )

    async def list_models(self) -> list[str]:
        try:
            page = await self._client().models.list(limit=300)
        except anthropic.APIError as exc:
            raise _error(exc) from exc
        return sorted(m.id for m in page.data)

    async def complete_json(self, system: str, prompt: str, schema: dict[str, Any]) -> Any:
        return await self._complete(system, prompt, schema, ())

    async def complete_json_images(
        self, system: str, prompt: str, schema: dict[str, Any], images: Sequence[Image]
    ) -> Any:
        return await self._complete(system, prompt, schema, images)

    async def _complete(
        self, system: str, prompt: str, schema: dict[str, Any], images: Sequence[Image]
    ) -> Any:
        # Schéma dans la consigne plutôt que `output_config.format`, qui refuse les bornes de nos
        # schémas (longueurs, minimum…) ; `generate` valide la réponse et redemande si besoin.
        rules = (
            f"{system}{JSON_HINT}\n\nSchéma JSON à respecter :\n"
            f"{json.dumps(schema, ensure_ascii=False)}"
        )
        content: list[ImageBlockParam | TextBlockParam] = [
            cast(
                ImageBlockParam,
                {
                    "type": "image",
                    "source": {"type": "base64", "media_type": i.media_type, "data": i.b64()},
                },
            )
            for i in images
        ]
        content.append({"type": "text", "text": prompt})
        try:
            async with self._client().messages.stream(
                model=self._model,
                max_tokens=MAX_TOKENS,
                system=rules,
                messages=[{"role": "user", "content": content}],
            ) as stream:
                message = await stream.get_final_message()
        except anthropic.APIError as exc:
            raise _error(exc) from exc
        usage = message.usage
        meter.report(
            usage.input_tokens
            + (usage.cache_creation_input_tokens or 0)
            + (usage.cache_read_input_tokens or 0),
            usage.output_tokens,
        )
        if message.stop_reason == "refusal":
            raise AIError("Claude : demande refusée par le modèle")
        if message.stop_reason == "max_tokens":
            raise AIError("Claude : réponse trop longue, coupée avant la fin")
        data = json_from_text("".join(b.text for b in message.content if b.type == "text"))
        if data is None:
            raise AIError("Claude : réponse sans JSON lisible")
        return data


def _error(exc: anthropic.APIError) -> AIError:
    if isinstance(exc, anthropic.AuthenticationError | anthropic.PermissionDeniedError):
        return AIError(f"Claude : clé refusée ({exc.status_code})")
    if isinstance(exc, anthropic.RateLimitError):
        return AIError("Claude : limite du fournisseur atteinte (429), réessaie plus tard")
    if isinstance(exc, anthropic.APIStatusError):
        return AIError(f"Claude : erreur {exc.status_code} ({exc.message[:300]})")
    return AIError(f"Claude : échec de l'appel ({type(exc).__name__})")
