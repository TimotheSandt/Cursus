"""Gemini via le SDK google-genai (clé API, offre gratuite possible)."""

import json
from typing import Any

from google import genai
from google.genai import types

from app.ai.base import AIError
from app.usage import meter


class GeminiProvider:
    name = "gemini"

    def __init__(self, api_key: str, model: str) -> None:
        self._client = genai.Client(api_key=api_key)
        self._model = model

    async def list_models(self) -> list[str]:
        """Modèles Gemini qui savent générer du texte, pour cette clé."""
        from app.ai.http import model_names

        try:
            pager = await self._client.aio.models.list()
            found = [
                {"name": (m.name or "").removeprefix("models/")}
                async for m in pager
                if "generateContent" in (m.supported_actions or [])
            ]
        except Exception as exc:  # réseau, clé invalide…
            raise AIError(f"Gemini : liste des modèles indisponible ({exc})") from exc
        return model_names(found, "name")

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
        usage = response.usage_metadata
        if usage is not None:
            # La réflexion (thoughts) est facturée comme de la sortie.
            meter.report(
                usage.prompt_token_count,
                (usage.candidates_token_count or 0) + (usage.thoughts_token_count or 0),
            )
        if not response.text:
            raise AIError("Gemini : réponse vide")
        try:
            return json.loads(response.text)
        except json.JSONDecodeError as exc:
            raise AIError(f"Gemini : JSON illisible ({exc})") from exc
