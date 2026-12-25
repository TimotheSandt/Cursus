"""Schémas envoyés à Gemini (AIP-18) : sans les bornes qui le font refuser la demande."""

import asyncio
import json
from types import SimpleNamespace
from typing import Any

import pytest
from pydantic import BaseModel, Field, ValidationError

from app.ai.base import AIError, generate, to_json_schema
from app.ai.gemini import GeminiProvider, without_bounds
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

    schema = without_bounds(to_json_schema(Item))
    assert bounds_in(schema) == set()
    props = schema["properties"]
    assert set(props) == {"pattern", "minimum", "names"} == set(schema["required"])
    assert props["pattern"]["description"] == "(5 caractères au plus)"
    assert props["minimum"]["description"] == "Une note (1 au moins, 9 au plus)"
    assert props["names"]["description"] == "(2 éléments au moins, 3 éléments au plus)"
    with pytest.raises(ValidationError):
        Item(pattern="abcdef", minimum=1, names=["a", "b"])


def test_schema_without_bounds_is_unchanged() -> None:
    schema = to_json_schema(LessonContent)
    assert without_bounds(schema) == schema
