"""ClaudeProvider : lecture de la sortie structurée, avec un SDK simulé."""

import asyncio
import logging
from typing import Any

import pytest
from claude_agent_sdk import ResultMessage

from app.ai import claude as claude_module
from app.ai.base import AIError
from app.ai.claude import ClaudeProvider

SCHEMA = {
    "type": "object",
    "properties": {"title": {"type": "string"}},
    "required": ["title"],
    "additionalProperties": False,
}


def _result(**kwargs: Any) -> ResultMessage:
    base: dict[str, Any] = {
        "subtype": "success",
        "duration_ms": 1,
        "duration_api_ms": 1,
        "is_error": False,
        "num_turns": 1,
        "session_id": "s",
    }
    return ResultMessage(**(base | kwargs))


@pytest.fixture
def fake_query(monkeypatch: pytest.MonkeyPatch) -> list[Any]:
    """Chaque appel à `query` renvoie le prochain ResultMessage de la liste ; options notées."""
    replies: list[Any] = []
    calls: list[Any] = []

    async def query(prompt: str, options: Any):  # type: ignore[no-untyped-def]
        calls.append(options)
        yield replies.pop(0)

    monkeypatch.setattr(claude_module, "query", query)
    replies.append(calls)  # dernier élément : la liste des appels, pour les assertions
    return replies


def _complete(replies: list[Any], *results: ResultMessage) -> tuple[Any, list[Any]]:
    calls = replies.pop()
    replies.extend(results)
    provider = ClaudeProvider("claude-sonnet-5-5", oauth_token="sk-ant-oat01-x")
    return asyncio.run(provider.complete_json("Système", "Prompt", SCHEMA)), calls


def test_structured_output_is_returned(fake_query: list[Any]) -> None:
    data, calls = _complete(fake_query, _result(structured_output={"title": "A"}))
    assert data == {"title": "A"}
    assert calls[0].output_format == {"type": "json_schema", "schema": SCHEMA}


def test_wrapped_output_is_unwrapped(fake_query: list[Any]) -> None:
    data, _ = _complete(fake_query, _result(structured_output={"output": {"title": "A"}}))
    assert data == {"title": "A"}


def test_json_in_final_text_is_used(fake_query: list[Any]) -> None:
    text = 'Voici le plan :\n```json\n{"title": "A"}\n```'
    data, calls = _complete(fake_query, _result(result=text))
    assert data == {"title": "A"}
    assert len(calls) == 1


def test_falls_back_to_plain_json_request(
    fake_query: list[Any], caplog: pytest.LogCaptureFixture
) -> None:
    failed = _result(
        subtype="error_max_structured_output_retries",
        is_error=True,
        result="Je n'ai pas pu respecter le schéma.",
        num_turns=6,
    )
    with caplog.at_level(logging.WARNING, logger="cursus.ai"):
        data, calls = _complete(fake_query, failed, _result(result='{"title": "B"}'))
    assert data == {"title": "B"}
    assert len(calls) == 2
    assert calls[1].output_format is None
    assert '"title"' in calls[1].system_prompt  # le schéma est donné dans la consigne
    assert "error_max_structured_output_retries" in caplog.text
    assert "Je n'ai pas pu respecter" in caplog.text  # réponse brute journalisée


def test_api_error_does_not_retry(fake_query: list[Any]) -> None:
    failed = _result(
        subtype="success", is_error=True, result="Invalid API key", api_error_status=401
    )
    with pytest.raises(AIError, match="Invalid API key"):
        _complete(fake_query, failed)


def test_no_json_at_all_is_an_error(
    fake_query: list[Any], caplog: pytest.LogCaptureFixture
) -> None:
    with (
        caplog.at_level(logging.WARNING, logger="cursus.ai"),
        pytest.raises(AIError, match="pas de sortie structurée"),
    ):
        _complete(fake_query, _result(result="Bonjour"), _result(result="Toujours rien"))
    assert "Toujours rien" in caplog.text
