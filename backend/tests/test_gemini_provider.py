"""Schémas envoyés à Gemini (AIP-18) : sans les bornes qui le font refuser la demande."""

import asyncio
import json
from types import SimpleNamespace
from typing import Any

import pytest
from google.genai import errors
from pydantic import BaseModel, Field, ValidationError

from app.ai.base import AIError, generate, to_json_schema
from app.ai.gemini import GeminiProvider, gemini_schema
from app.courses.blocks import LessonContent
from app.courses.review import ScopeReview

BOUNDS = {
    "minLength",
    "maxLength",
    "pattern",
    "minItems",
    "maxItems",
    "minimum",
    "maximum",
    "exclusiveMinimum",
    "exclusiveMaximum",
    "multipleOf",
    "format",
}


def bounds_in(node: Any) -> set[str]:
    """Mots-clés de bornes d'un schéma (pas les champs qui porteraient le même nom)."""
    if isinstance(node, list):
        return set().union(*(bounds_in(v) for v in node))
    if not isinstance(node, dict):
        return set()
    found = BOUNDS & node.keys()
    for key, value in node.items():
        found |= bounds_in(list(value.values()) if key == "properties" else value)
    return found


class FakeModels:
    """Refuse les schémas à bornes, comme Gemini avec ScopeReview (400 INVALID_ARGUMENT)."""

    def __init__(self, answer: dict[str, Any]) -> None:
        self.answer = answer
        self.schemas: list[Any] = []

    async def generate_content(self, *, model: str, contents: Any, config: Any) -> Any:
        self.schemas.append(config.response_json_schema)
        if bounds_in(config.response_json_schema):
            raise RuntimeError("400 INVALID_ARGUMENT : too many states for serving")
        return SimpleNamespace(text=json.dumps(self.answer), usage_metadata=None)


def gemini(answer: dict[str, Any]) -> tuple[GeminiProvider, FakeModels]:
    provider = GeminiProvider("cle", "gemini-3.8-flash")
    models = FakeModels(answer)
    provider._client = SimpleNamespace(aio=SimpleNamespace(models=models))  # type: ignore[assignment]
    return provider, models


REVIEW = {
    "overview": "Bon niveau.",
    "lessons": [
        {
            "verdict": "bon",
            "summary": "Claire.",
            "issues": [],
            "suggestions": [],
            "exercise_ideas": [],
            "lesson": 1,
        }
    ],
}


def test_scope_review_is_accepted_by_gemini() -> None:
    assert bounds_in(to_json_schema(ScopeReview))  # le schéma d'origine garde ses bornes
    provider, models = gemini(REVIEW)
    result = asyncio.run(generate(provider, "système", "consigne", ScopeReview))
    assert result.lessons[0].verdict == "bon"
    assert len(models.schemas) == 1


def test_bounds_are_still_checked_on_the_answer() -> None:
    """Une réponse hors bornes est redemandée puis refusée : seule la demande est allégée."""
    provider, models = gemini({**REVIEW, "overview": "x" * 2000})
    with pytest.raises(AIError, match="invalide après 2 essais"):
        asyncio.run(generate(provider, "système", "consigne", ScopeReview))
    assert len(models.schemas) == 2


def test_bounds_are_told_in_the_description() -> None:
    class Item(BaseModel):
        # Champs qui portent le nom d'un mot-clé de schéma : gardés.
        pattern: str = Field(max_length=5)
        minimum: int = Field(ge=1, le=9, description="Une note")
        names: list[str] = Field(min_length=2, max_length=3)

    schema = gemini_schema(to_json_schema(Item))
    assert bounds_in(schema) == set()
    props = schema["properties"]
    assert set(props) == {"pattern", "minimum", "names"} == set(schema["required"])
    assert props["pattern"]["description"] == "(5 caractères au plus)"
    assert props["minimum"]["description"] == "Une note (1 au moins, 9 au plus)"
    assert props["names"]["description"] == "(2 éléments au moins, 3 éléments au plus)"
    with pytest.raises(ValidationError):
        Item(pattern="abcdef", minimum=1, names=["a", "b"])


def test_block_types_are_given_as_enum() -> None:
    """Gemini n'applique pas « const » : il écrivait des blocs de type « markdown »."""
    schema = gemini_schema(to_json_schema(LessonContent))
    kinds = [b["properties"]["type"] for b in schema["properties"]["blocks"]["items"]["anyOf"]]
    assert {"type": "string", "enum": ["text"]} in kinds
    assert '"const"' not in json.dumps(schema)


class RefusesSchemas(FakeModels):
    """Refuse tout schéma, avec l'erreur du SDK."""

    def __init__(self, answer: dict[str, Any], message: str) -> None:
        super().__init__(answer)
        self.message = message
        self.systems: list[str] = []

    async def generate_content(self, *, model: str, contents: Any, config: Any) -> Any:
        self.systems.append(config.system_instruction)
        if config.response_json_schema:
            error = {"code": 400, "message": self.message, "status": "INVALID_ARGUMENT"}
            raise errors.ClientError(400, {"error": error})
        return await super().generate_content(model=model, contents=contents, config=config)


def refusing(message: str) -> tuple[GeminiProvider, RefusesSchemas]:
    provider, _ = gemini(REVIEW)
    models = RefusesSchemas(REVIEW, message)
    provider._client = SimpleNamespace(aio=SimpleNamespace(models=models))  # type: ignore[assignment]
    return provider, models


def test_refused_schema_is_given_in_the_prompt() -> None:
    provider, models = refusing("The specified schema … too many states for serving")
    result = asyncio.run(generate(provider, "système", "consigne", ScopeReview))
    assert result.overview == "Bon niveau."
    assert len(models.systems) == 2 and "exercise_ideas" in models.systems[1]


def test_other_errors_are_not_retried() -> None:
    provider, models = refusing("API key not valid")
    with pytest.raises(AIError, match="API key not valid"):
        asyncio.run(generate(provider, "système", "consigne", ScopeReview))
    assert len(models.systems) == 1
