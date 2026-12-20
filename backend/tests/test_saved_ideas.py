"""Idées de cours gardées pour plus tard (CRS-12) : garder, sans doublon, retirer, isolation."""

from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient

from app.courses import saved_ideas
from tests.conftest import PLAN, FakeProvider


def test_keep_an_idea_without_generating_anything(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    saved = client.post(
        "/api/ideas",
        json={"topic": "  Les   fractales ", "reason": "Vu en Culture G", "source": "culture"},
    )

    assert saved.status_code == 200, saved.text
    assert saved.json() | {"id": 0} == {
        "id": 0,
        "topic": "Les fractales",
        "reason": "Vu en Culture G",
        "source": "culture",
    }
    assert fake_provider.prompts == []  # rien n'est généré
    assert client.get("/api/courses").json() == []
    assert [i["topic"] for i in client.get("/api/ideas").json()] == ["Les fractales"]


def test_same_idea_kept_once_newest_first(client: TestClient) -> None:
    first = client.post("/api/ideas", json={"topic": "Les fractales"}).json()
    client.post("/api/ideas", json={"topic": "Le jazz modal", "source": "creation"})
    again = client.post("/api/ideas", json={"topic": "les FRACTALES"}).json()

    assert again == first
    assert [i["topic"] for i in client.get("/api/ideas").json()] == [
        "Le jazz modal",
        "Les fractales",
    ]


def test_bad_ideas_are_refused(client: TestClient) -> None:
    assert client.post("/api/ideas", json={"topic": "     "}).status_code == 422
    assert client.post("/api/ideas", json={"topic": "x" * 201}).status_code == 422
    assert client.post("/api/ideas", json={"topic": "ok ok", "source": "?"}).status_code == 422


def test_too_many_ideas(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(saved_ideas, "MAX_IDEAS", 2)
    client.post("/api/ideas", json={"topic": "Un sujet"})
    client.post("/api/ideas", json={"topic": "Deux sujets"})
    refused = client.post("/api/ideas", json={"topic": "Trois sujets"})
    assert refused.status_code == 409
    assert "retire" in refused.json()["detail"]


def test_remove_an_idea(client: TestClient) -> None:
    idea = client.post("/api/ideas", json={"topic": "Les fractales"}).json()

    assert client.delete(f"/api/ideas/{idea['id']}").status_code == 204
    assert client.get("/api/ideas").json() == []
    assert client.delete(f"/api/ideas/{idea['id']}").status_code == 404


def test_creating_the_course_removes_the_idea(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    client.post("/api/ideas", json={"topic": "Électricité"})
    client.post("/api/ideas", json={"topic": "Le jazz modal"})
    fake_provider.responses.extend(PLAN)

    created = client.post("/api/courses", json={"topic": " électricité "})

    assert created.status_code == 201, created.text
    assert [i["topic"] for i in client.get("/api/ideas").json()] == ["Le jazz modal"]


def test_ideas_are_private(client: TestClient, new_client: Callable[[str], TestClient]) -> None:
    idea = client.post("/api/ideas", json={"topic": "Les fractales"}).json()
    stranger = new_client("intrus@example.com")

    assert stranger.get("/api/ideas").json() == []
    assert stranger.delete(f"/api/ideas/{idea['id']}").status_code == 404
    # Le même sujet peut être gardé par un autre compte.
    assert stranger.post("/api/ideas", json={"topic": "Les fractales"}).status_code == 200
    assert len(client.get("/api/ideas").json()) == 1
    assert client.get("/api/ideas").json()[0]["id"] == idea["id"]
