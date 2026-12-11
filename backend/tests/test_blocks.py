import json
from typing import Any

import pytest
from pydantic import ValidationError

from app.ai.base import to_json_schema
from app.courses.blocks import LessonContent
from tests.conftest import LESSON


def _lesson_with(block: dict[str, Any]) -> dict[str, Any]:
    return {"blocks": [*LESSON["blocks"], block]}


def test_valid_lesson_parses() -> None:
    content = LessonContent.model_validate(LESSON)
    assert [b.type for b in content.blocks] == ["text", "function_plot", "quiz"]


@pytest.mark.parametrize(
    ("block", "message"),
    [
        (
            {
                "type": "quiz",
                "question": "?",
                "choices": ["a", "b"],
                "correct_index": 2,
                "explanation": "",
            },
            "correct_index",
        ),
        ({"type": "ordering", "prompt": "?", "items": ["a"], "explanation": ""}, "au moins 2"),
        ({"type": "fill_blank", "prompt": "sans trou", "answers": ["x"], "explanation": ""}, "___"),
        (
            {"type": "numeric", "prompt": "?", "answer": 1, "tolerance": -1, "explanation": ""},
            "tolerance",
        ),
        ({"type": "inconnu"}, "does not match"),
    ],
)
def test_invalid_blocks_are_rejected(block: dict[str, Any], message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        LessonContent.model_validate(_lesson_with(block))


def test_plot_param_default_must_be_in_range() -> None:
    lesson = json.loads(json.dumps(LESSON))
    lesson["blocks"][1]["params"][0]["default"] = 500
    with pytest.raises(ValidationError, match="default"):
        LessonContent.model_validate(lesson)


def test_lesson_needs_an_interactive_block() -> None:
    text = {"type": "text", "markdown": "a"}
    with pytest.raises(ValidationError, match="interactif"):
        LessonContent.model_validate({"blocks": [text, text, text]})


def test_json_schema_has_no_refs_and_closed_objects() -> None:
    schema = to_json_schema(LessonContent)
    dumped = json.dumps(schema)
    assert "$ref" not in dumped and "oneOf" not in dumped and "discriminator" not in dumped
    variants = schema["properties"]["blocks"]["items"]["anyOf"]
    assert len(variants) == 8
    assert all(v["additionalProperties"] is False for v in variants)
