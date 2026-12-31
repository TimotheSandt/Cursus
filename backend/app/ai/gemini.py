"""Gemini via le SDK google-genai (clé API, offre gratuite possible)."""

import json
import logging
from collections.abc import Sequence
from typing import Any

from google import genai
from google.genai import errors, types

from app.ai.base import AIError, Image
from app.usage import meter

logger = logging.getLogger("cursus.ai")

# Bornes de schéma, dites en clair à l'IA (None : retirées sans rien dire).
_BOUNDS: dict[str, str | None] = {
    "minLength": "{} caractères au moins",
    "maxLength": "{} caractères au plus",
    "minItems": "{} éléments au moins",
    "maxItems": "{} éléments au plus",
    "minimum": "{} au moins",
    "exclusiveMinimum": "plus de {}",
    "maximum": "{} au plus",
    "exclusiveMaximum": "moins de {}",
    "multipleOf": "multiple de {}",
    "pattern": "au format {}",
    "format": None,
}


def gemini_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """Schéma que Gemini sait suivre : sans bornes (longueurs, nombre d'éléments, minimum…),
    dites dans la description, et « enum » au lieu de « const ».

    Gemini compile le schéma en automate et refuse la demande quand des bornes sont imbriquées
    (« too many states for serving », vu avec la relecture d'un niveau : 8 avis de 15 problèmes
    de 800 caractères). La réponse reste vérifiée avec toutes ses bornes par `base.generate`.

    « const » n'est pas dans les mots-clés que Gemini applique : il inventait le type des blocs
    d'une leçon (« markdown » au lieu de « text »)."""

    def walk(node: Any) -> Any:
        if isinstance(node, list):
            return [walk(v) for v in node]
        if not isinstance(node, dict):
            return node
        out: dict[str, Any] = {}
        for key, value in node.items():
            if key == "properties":
                # Noms de champs, pas mots-clés : un champ « pattern » est gardé.
                out[key] = {name: walk(sub) for name, sub in value.items()}
            elif key == "const":
                out["enum"] = [value]
            elif key not in _BOUNDS:
                out[key] = walk(value)
        told = [
            text.format(node[key])
            for key, text in _BOUNDS.items()
            if text and key in node and (key, node[key]) != ("minLength", 1)
        ]
        if told:
            out["description"] = f"{node.get('description', '')} ({', '.join(told)})".strip()
        return out

    result: dict[str, Any] = walk(schema)
    return result


def _schema_refused(exc: Exception) -> bool:
    """Gemini refuse le schéma lui-même (trop complexe), pas la demande."""
    return isinstance(exc, errors.ClientError) and exc.code == 400 and "schema" in str(exc).lower()


class GeminiProvider:
    name = "gemini"
    vision = True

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
        return await self._complete(system, prompt, schema)

    async def complete_json_images(
        self, system: str, prompt: str, schema: dict[str, Any], images: Sequence[Image]
    ) -> Any:
        parts: list[Any] = [
            types.Part.from_bytes(data=i.data, mime_type=i.media_type) for i in images
        ]
        return await self._complete(system, [*parts, prompt], schema)

    async def _complete(self, system: str, contents: Any, schema: dict[str, Any]) -> Any:
        config = types.GenerateContentConfig(
            system_instruction=system,
            response_mime_type="application/json",
            response_json_schema=gemini_schema(schema),
        )
        try:
            try:
                response = await self._client.aio.models.generate_content(
                    model=self._model, contents=contents, config=config
                )
            except errors.ClientError as exc:
                if not _schema_refused(exc):
                    raise
                # Schéma trop complexe pour lui : JSON simple, schéma donné dans la consigne.
                logger.warning("Gemini refuse le schéma, essai en JSON simple : %s", exc)
                config = types.GenerateContentConfig(
                    system_instruction=f"{system}\n\nRéponds uniquement par un objet JSON qui "
                    f"respecte ce schéma :\n{json.dumps(schema, ensure_ascii=False)}",
                    response_mime_type="application/json",
                )
                response = await self._client.aio.models.generate_content(
                    model=self._model, contents=contents, config=config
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
