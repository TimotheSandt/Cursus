"""Gemini via le SDK google-genai (clé API, offre gratuite possible)."""

import json
from typing import Any

from google import genai
from google.genai import types

from app.ai.base import AIError


class GeminiProvider:
    name = "gemini"

    def __init__(self, api_key: str, model: str) -> None:
        self._client = genai.Client(api_key=api_key)
        self._model = model

    async def complete_json(self, system: str, prompt: str, schema: dict[str, Any]) -> Any:
        config = types.GenerateContentConfig(
            system_instruction=system,
            response_mime_type="application/json",
            response_json_schema=schema,
        )
        try:
            response = await self._client.aio.models.generate_content(
                model=self._model, contents=prompt, config=config
            )
        except Exception as exc:  # erreurs réseau, quota (429), clé invalide…
            raise AIError(f"Gemini : échec de l'appel ({exc})") from exc
        if not response.text:
            raise AIError("Gemini : réponse vide")
        try:
            return json.loads(response.text)
        except json.JSONDecodeError as exc:
            raise AIError(f"Gemini : JSON illisible ({exc})") from exc
