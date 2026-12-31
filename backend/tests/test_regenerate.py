"""Régénérer un cours (CAD-06..08) : ce qu'on garde de l'ancien, nouveautés de Cursus, sources qui
ont changé, et niveaux très proches de ce qu'on avait déjà fait."""

from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.courses import regenerate
from app.documents.extract import Page
from app.documents.web import WebError, WebPage
from tests.conftest import LEVEL_CONTENT, LEVEL_PLAN, PLAN, FakeProvider

BRIEF = "- Plus de montages"


def _get(client: TestClient, course_id: int) -> Any:
    return client.get(f"/api/courses/{course_id}").json()


def _course(client: TestClient, fake: FakeProvider, **body: Any) -> Any:
    fake.responses.extend([*PLAN, *LEVEL_CONTENT])
    created = client.post(
        "/api/courses", json={"topic": "électricité", "generate_all": True, **body}
    ).json()
    return _get(client, created["id"])


def _plan(*like_old: list[int]) -> dict[str, Any]:
    """Plan de niveau dont chaque module reprend ces parties de l'ancien cours."""
    modules: list[Any] = LEVEL_PLAN["modules"]
    return {
        "modules": [
            {**modules[i % len(modules)], "title": f"Nouveau {i}", "like_old": like}
            for i, like in enumerate(like_old)
        ]
    }


def _pass(client: TestClient, level: dict[str, Any]) -> None:
    client.post(f"/api/lessons/{level['recap_lesson_id']}/seen")
    url = f"/api/lessons/{level['exam_lesson_id']}/progress"
    assert client.post(url, json={"correct": 10, "total": 10}).status_code == 200


def _reorient(client: TestClient, course: Any, **body: Any) -> Any:
    done = client.post(f"/api/courses/{course['id']}/reorient", json=body)
    assert done.status_code == 202, done.text
    return _get(client, course["id"])


def test_what_is_taken_from_the_old_course(client: TestClient, fake_provider: FakeProvider) -> None:
    course = _course(client, fake_provider)
    old = "- Les bases : Le courant ; La tension"

    # De zéro : pas de choix de parties, et l'IA ne voit pas l'ancien plan.
    fake_provider.responses.extend([*PLAN, *LEVEL_CONTENT])
    after = _reorient(client, course, brief=BRIEF, keep="none", generate_all=True)
    outline = fake_provider.prompts[-len([*PLAN, *LEVEL_CONTENT])]
    assert after["status"] == "ready" and old not in outline and BRIEF in outline

    # Des idées : tout est réécrit, en voyant l'ancien plan.
    fake_provider.responses.extend([*PLAN, *LEVEL_CONTENT])
    after = _reorient(client, course, brief=BRIEF, keep="ideas", generate_all=True)
    outline = fake_provider.prompts[-len([*PLAN, *LEVEL_CONTENT])]
    assert after["status"] == "ready" and "<ancien_cours>" in outline and old in outline

    # Des parties : l'IA choisit d'abord lesquelles rester telles quelles.
    fake_provider.responses.extend([{"keep": [1]}, *PLAN])
    after = _reorient(client, course, brief=BRIEF)
    choice, outline = fake_provider.prompts[-3:-1]
    assert "<parties_existantes>" in choice and "exercices :" not in choice
    assert "<ancien_cours>" in outline and "<parties_gardees>" in outline
    assert after["lessons_generated"] > 0


def test_new_features_are_a_reason_on_their_own(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    course = _course(client, fake_provider, brief="- Pour mon examen")
    url = f"/api/courses/{course['id']}/reorient"
    assert client.post(url, json={}).status_code == 422

    fake_provider.responses.extend([{"keep": []}, *PLAN])
    after = _reorient(client, course, modernize=True)
    choice, outline = fake_provider.prompts[-3:-1]
    # Les attentes d'avant restent.
    assert after["brief"] == "- Pour mon examen" and "- Pour mon examen" in outline
    # L'IA compare les exercices de chaque partie à ceux qui existent maintenant.
    assert "[exercices : " in choice and "simulation" in choice
    assert "sépare-le en chemins" in outline


def test_levels_close_to_what_was_done_are_flagged_for_that_account_only(
    client: TestClient, fake_provider: FakeProvider, new_client: Any
) -> None:
    course = _course(client, fake_provider)
    token = client.post(f"/api/courses/{course['id']}/sharing/link").json()["link_token"]
    friend = new_client("ami@example.com")
    friend.post(f"/api/shared/{token}")
    level = course["levels"][0]
    assert not level["already_seen"]
    _pass(client, level)

    fake_provider.responses.extend([PLAN[0], _plan([1], [2, 1, 99])])
    after = _reorient(client, course, brief=BRIEF, keep="ideas")
    prompt = fake_provider.prompts[-1]
    assert "<deja_fait>" in prompt and "1. « Les bases »" in prompt
    level = after["levels"][0]
    # Indication seulement : rien n'est validé d'office.
    assert level["already_seen"] and not level["validated"]
    assert not _get(friend, course["id"])["levels"][0]["already_seen"]

    # Encore régénéré avant d'avoir repassé le niveau : on s'en souvient.
    fake_provider.responses.extend([PLAN[0], _plan([1], [2])])
    again = _reorient(client, course, brief=BRIEF, keep="none")
    assert again["levels"][0]["already_seen"]
    fake_provider.responses.extend(LEVEL_CONTENT)
    client.post(f"/api/courses/{course['id']}/generate")
    _pass(client, again["levels"][0])
    assert not _get(client, course["id"])["levels"][0]["already_seen"]  # Validé : plus utile.

    # Trop de nouveau contenu : pas d'indication.
    fake_provider.responses.extend([PLAN[0], _plan([1], [], [])])
    other = _reorient(client, course, brief=BRIEF, keep="ideas")
    assert not other["levels"][0]["already_seen"]


def test_nothing_done_nothing_flagged(client: TestClient, fake_provider: FakeProvider) -> None:
    course = _course(client, fake_provider)
    fake_provider.responses.extend([PLAN[0], _plan([1], [2])])
    after = _reorient(client, course, brief=BRIEF, keep="ideas")
    assert "<deja_fait>" not in fake_provider.prompts[-1]
    assert not after["levels"][0]["already_seen"]


def test_compare_two_versions_of_a_page() -> None:
    text = " ".join(f"mot{i}" for i in range(400))
    assert regenerate.compare_texts(text, text.upper()) == "same"
    assert regenerate.compare_texts(text, text + " " + "ajout " * 60) == "same"
    longer = text + " " + " ".join(f"ajout{i}" for i in range(100))
    assert regenerate.compare_texts(text, longer) == "changed"
    assert regenerate.compare_texts(text, "tout autre contenu, sans rapport") == "very_different"
    assert regenerate.compare_texts("", "") == "same"


def test_course_sources_that_changed_online(
    client: TestClient,
    fake_provider: FakeProvider,
    new_client: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pages = {
        name: " ".join(f"{name}{i}" for i in range(300)) for name in ("stable", "refaite", "morte")
    }

    async def fetch(url: str) -> WebPage:
        name = url.rsplit("/", 1)[-1]
        if name not in pages:
            raise WebError("Page introuvable")
        return WebPage(url=url, title=name, kind="web", size=10, pages=[Page(None, pages[name])])

    monkeypatch.setattr("app.documents.service.fetch_page", fetch)
    monkeypatch.setattr("app.courses.regenerate.fetch_page", fetch)
    ids = [
        client.post("/api/documents/url", json={"url": f"https://exemple.fr/{n}"}).json()["id"]
        for n in pages
    ]
    course = _course(client, fake_provider, document_ids=ids)
    url = f"/api/courses/{course['id']}/sources/check"
    assert {s["state"] for s in client.post(url).json()} == {"same"}

    pages["refaite"] = "Une page entièrement réécrite sur les moteurs"
    del pages["morte"]
    states = {s["filename"]: s["state"] for s in client.post(url).json()}
    assert states == {"stable": "same", "refaite": "very_different", "morte": "unreachable"}
    assert new_client("autre@example.com").post(url).status_code in (403, 404)

    # Page relue puis cours régénéré avec elle : les nouvelles sources suffisent comme raison.
    new = client.post("/api/documents/url", json={"url": "https://exemple.fr/refaite"}).json()
    fake_provider.responses.extend([*PLAN])
    after = _reorient(client, course, keep="none", document_ids=[ids[0], new["id"]])
    assert [d["id"] for d in after["documents"]] == [ids[0], new["id"]]
    assert "moteurs" in fake_provider.prompts[-2]
    # Un document d'un autre compte : refusé.
    stranger = new_client("tiers@example.com")
    theirs = stranger.post("/api/documents/url", json={"url": "https://exemple.fr/stable"}).json()
    refused = client.post(
        f"/api/courses/{course['id']}/reorient", json={"document_ids": [theirs["id"]]}
    )
    assert refused.status_code == 422
