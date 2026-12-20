"""Vraies images (EXO-02) : Commons, IA qui voit, choix et analyse, correction sur l'image."""

import asyncio
import json
from collections.abc import Iterator, Sequence
from typing import Any

import httpx2
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.ai import claude as claude_module
from app.ai.base import AIError, Image, generate, sees_images
from app.ai.claude import ClaudeProvider
from app.ai.http import OllamaProvider, OpenAICompatibleProvider, _HttpProvider
from app.ai.roles import LabeledProvider
from app.courses.blocks import ImageSpec, OpenAnswerBlock
from app.courses.grading import grade
from app.images.commons import Commons
from app.images.resolve import Pick, resolve_images
from tests.conftest import PLAN, FakeProvider

PNG = b"\x89PNG\r\n\x1a\nfaux"


def _page(n: int, url: str | None = None) -> dict[str, Any]:
    return {
        "title": f"File:Rue {n}.jpg",
        "index": n,
        "imageinfo": [
            {
                "thumburl": url
                or f"https://upload.wikimedia.org/thumb/rue{n}.jpg/1024px-rue{n}.jpg",
                "thumbwidth": 1024,
                "thumbheight": 683,
                "descriptionurl": f"https://commons.wikimedia.org/wiki/File:Rue_{n}.jpg",
                "extmetadata": {
                    "Artist": {"value": '<a href="//x">Jeanne <b>Dupont</b></a>'},
                    "LicenseShortName": {"value": "CC BY-SA 4.0"},
                    "LicenseUrl": {"value": "https://creativecommons.org/licenses/by-sa/4.0"},
                    "ImageDescription": {"value": f"Une rue avec un tram ({n})"},
                },
            }
        ],
    }


@pytest.fixture
def commons() -> Iterator[list[httpx2.Request]]:
    """Commons simulé : 3 résultats (dont un hors de upload.wikimedia.org, ignoré)."""
    calls: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        calls.append(request)
        if request.url.host == "commons.wikimedia.org":
            pages = [_page(2), _page(1), _page(3, "https://ailleurs.example/x.jpg")]
            return httpx2.Response(200, json={"query": {"pages": pages}})
        return httpx2.Response(200, content=PNG)

    Commons.transport = httpx2.MockTransport(handler)
    yield calls
    Commons.transport = None


class SeeingProvider(FakeProvider):
    """Faux fournisseur qui voit les images : note les images reçues."""

    vision = True

    def __init__(self, responses: list[Any] | None = None) -> None:
        super().__init__(responses)
        self.images: list[list[Image]] = []

    async def complete_json_images(
        self, system: str, prompt: str, schema: dict[str, Any], images: Sequence[Image]
    ) -> Any:
        self.images.append(list(images))
        return await self.complete_json(system, prompt, schema)


IMAGE: dict[str, Any] = {
    "type": "image",
    "image": {"query": "tram street", "alt": "Une rue"},
    "caption": "Regarde",
}
QUESTION: dict[str, Any] = {
    "type": "open_answer",
    "prompt": "Où et quand cette photo a-t-elle été prise ?",
    "expected": ["Un tram", "Une enseigne"],
    "method": "Lister puis recouper.",
    "model_answer": "Tram et enseigne.",
    "image": {"query": "tram street cafe", "alt": "Rue avec un café"},
}
PICK: dict[str, Any] = {
    "choice": 1,
    "reason": "Plus nette.",
    "seen": "Tram rouge, enseigne « Café Lumière », ombres longues.",
    "expected": ["Le tram rouge", "L'enseigne Café Lumière", "Les ombres longues"],
    "method": "Relever chaque indice, le vérifier, recouper.",
    "model_answer": "Une ville à tram, fin de journée.",
}


def test_commons_results_keep_free_images_with_credit(commons: list[httpx2.Request]) -> None:
    found = asyncio.run(Commons.search("tram street"))
    assert [c.title for c in found] == ["Rue 1.jpg", "Rue 2.jpg"]
    # Miniature ramenée sur upload.wikimedia.org, sans paramètres de suivi.
    assert found[0].url == "https://upload.wikimedia.org/thumb/rue1.jpg/1024px-rue1.jpg"
    assert found[0].author == "Jeanne Dupont" and found[0].license == "CC BY-SA 4.0"
    assert commons[0].url.params["gsrsearch"] == "tram street filetype:bitmap"
    assert "Cursus" in commons[0].headers["user-agent"]


def test_the_admin_contact_goes_in_the_user_agent(monkeypatch: pytest.MonkeyPatch) -> None:
    from app import config
    from app.images.commons import user_agent

    monkeypatch.setattr(
        config, "get_settings", lambda: config.Settings(commons_contact="site.example")
    )
    assert user_agent() == "Cursus/1.0 (site.example)"


def test_a_burst_limit_is_retried_once(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.images import commons as commons_module

    monkeypatch.setattr(commons_module, "MAX_RETRY_WAIT", 0.0)
    replies = iter(
        [httpx2.Response(429, headers={"retry-after": "1"}), httpx2.Response(200, content=PNG)]
    )
    Commons.transport = httpx2.MockTransport(lambda request: next(replies))
    try:
        image = asyncio.run(Commons.download("https://upload.wikimedia.org/a/b.png"))
        assert image.data == PNG and image.media_type == "image/png"
    finally:
        Commons.transport = None


def test_only_commons_images_are_accepted() -> None:
    with pytest.raises(ValidationError, match="Wikimedia Commons"):
        ImageSpec.model_validate({"query": "x", "alt": "x", "url": "https://evil.example/a.png"})
    with pytest.raises(Exception, match="refusée"):
        asyncio.run(Commons.download("https://evil.example/a.png"))


def test_without_vision_the_first_image_is_kept_unchecked(commons: list[httpx2.Request]) -> None:
    provider = FakeProvider()
    blocks = asyncio.run(resolve_images(provider, [IMAGE, QUESTION]))
    assert blocks[0]["image"]["url"].endswith("1024px-rue1.jpg")
    assert blocks[0]["image"]["seen"] is None
    assert blocks[1]["expected"] == QUESTION["expected"]
    assert not provider.prompts


def test_seeing_ai_picks_describes_and_rewrites_the_question(
    commons: list[httpx2.Request],
) -> None:
    provider = SeeingProvider([PICK])
    blocks = asyncio.run(resolve_images(provider, [QUESTION]))
    question = OpenAnswerBlock.model_validate(blocks[0])
    assert question.image is not None
    assert question.image.url and question.image.url.endswith("1024px-rue2.jpg")
    assert question.image.seen == PICK["seen"]
    assert question.expected == PICK["expected"]
    assert len(provider.images[0]) == 2 and provider.images[0][0].media_type == "image/jpeg"
    assert "<candidates>" in provider.prompts[0] and "Un tram" in provider.prompts[0]


def test_image_block_is_dropped_when_nothing_fits(commons: list[httpx2.Request]) -> None:
    provider = SeeingProvider([{**PICK, "choice": None, "expected": []}])
    assert asyncio.run(resolve_images(provider, [IMAGE])) == []


def test_pick_needs_a_full_rubric() -> None:
    with pytest.raises(ValidationError):
        Pick.model_validate({**PICK, "expected": ["seul"]})


def test_grading_shows_the_image_to_a_seeing_ai(commons: list[httpx2.Request]) -> None:
    block = OpenAnswerBlock.model_validate(
        {
            **QUESTION,
            "image": {
                **QUESTION["image"],
                "url": "https://upload.wikimedia.org/thumb/rue1.jpg/1024px-rue1.jpg",
                "seen": "Un tram rouge.",
            },
        }
    )
    verdict = {
        "points": [
            {"index": 0, "status": "trouve", "comment": "ok"},
            {"index": 1, "status": "manque", "comment": "non"},
        ],
        "extra": [],
        "overanalysis": [],
        "errors": [],
        "method": "bonne",
        "method_comment": "ok",
        "score": 50,
        "confidence": "haute",
        "doubts": [],
        "summary": "ok",
    }
    seeing = SeeingProvider([verdict])
    asyncio.run(grade(seeing, block, "Un tram."))
    assert len(seeing.images[0]) == 1
    assert "Image analysée : jointe" in seeing.prompts[0] and "Un tram rouge." in seeing.prompts[0]

    blind = FakeProvider([verdict])
    asyncio.run(grade(blind, block, "Un tram."))
    assert "Image analysée : non jointe" in blind.prompts[0]

    # Un modèle qui se dit capable de voir mais refuse les images : correction sans l'image.
    class Refusing(SeeingProvider):
        async def complete_json_images(
            self, system: str, prompt: str, schema: dict[str, Any], images: Sequence[Image]
        ) -> Any:
            raise AIError("Ce modèle n'accepte pas les images.")

    refusing = Refusing([verdict])
    out = asyncio.run(grade(refusing, block, "Un tram."))
    assert out.score == 50
    assert "Image analysée : non jointe" in refusing.prompts[0]


def test_labeled_provider_forwards_images() -> None:
    inner = SeeingProvider([{"a": 1}])
    labeled = LabeledProvider(inner, "x")
    assert sees_images(labeled) and not sees_images(LabeledProvider(FakeProvider(), "y"))
    from pydantic import BaseModel

    class A(BaseModel):
        a: int

    out = asyncio.run(generate(labeled, "s", "p", A, images=[Image(PNG, "image/png")]))
    assert out.a == 1 and len(inner.images) == 1


def test_lesson_generation_fills_its_images(
    client: TestClient, fake_provider: FakeProvider, commons: list[httpx2.Request]
) -> None:
    fake_provider.responses.extend(PLAN)
    course_id = client.post("/api/courses", json={"topic": "OSINT"}).json()["id"]
    course = client.get(f"/api/courses/{course_id}").json()
    lesson_id = course["levels"][0]["modules"][1]["lessons"][0]["id"]
    text = {"type": "text", "markdown": "Une photo dit beaucoup."}
    fake_provider.responses.append({"blocks": [text, IMAGE, QUESTION]})
    assert client.post(f"/api/lessons/{lesson_id}/generate").status_code in (200, 202)
    blocks = client.get(f"/api/lessons/{lesson_id}").json()["blocks"]
    assert blocks[1]["image"]["license"] == "CC BY-SA 4.0"
    assert blocks[2]["image"]["page_url"].startswith("https://commons.wikimedia.org/")


# --- Images envoyées par chaque fournisseur -------------------------------------------------


def test_claude_sends_images_as_a_user_message(monkeypatch: pytest.MonkeyPatch) -> None:
    from claude_agent_sdk import ResultMessage

    seen: list[Any] = []

    async def query(prompt: Any, options: Any):  # type: ignore[no-untyped-def]
        seen.extend([m async for m in prompt])
        yield ResultMessage(
            subtype="success",
            duration_ms=1,
            duration_api_ms=1,
            is_error=False,
            num_turns=1,
            session_id="s",
            structured_output={"a": 1},
        )

    monkeypatch.setattr(claude_module, "query", query)
    provider = ClaudeProvider("claude-sonnet-5-5", api_key="sk-ant-x")
    out = asyncio.run(
        provider.complete_json_images("s", "Décris", {"type": "object"}, [Image(PNG, "image/png")])
    )
    assert out == {"a": 1}
    content = seen[0]["message"]["content"]
    assert content[0]["type"] == "image" and content[0]["source"]["media_type"] == "image/png"
    assert content[1] == {"type": "text", "text": "Décris"}


def _capture(reply: dict[str, Any]) -> list[httpx2.Request]:
    calls: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        calls.append(request)
        return httpx2.Response(200, json=reply)

    _HttpProvider.transport = httpx2.MockTransport(handler)
    return calls


def test_openai_and_ollama_send_images() -> None:
    try:
        calls = _capture({"choices": [{"message": {"content": '{"a": 1}'}}]})
        openai = OpenAICompatibleProvider("T", "http://llm.local/v1", "m", None, public_only=False)
        asyncio.run(openai.complete_json_images("s", "q", {}, [Image(PNG, "image/png")]))
        content = json.loads(calls[0].content)["messages"][1]["content"]
        assert content[0]["image_url"]["url"].startswith("data:image/png;base64,")
        assert content[1] == {"type": "text", "text": "q"}

        calls = _capture({"message": {"content": '{"a": 1}'}})
        ollama = OllamaProvider("http://localhost:11434", "m", None, public_only=False)
        asyncio.run(ollama.complete_json_images("s", "q", {}, [Image(PNG, "image/png")]))
        user = json.loads(calls[0].content)["messages"][1]
        assert user["content"] == "q" and len(user["images"]) == 1
    finally:
        _HttpProvider.transport = None
