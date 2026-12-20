"""Idées de cours gardées pour plus tard (CRS-12) : garder, sans doublon, retirer, isolation."""

from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.courses import saved_ideas
from app.models import SavedIdea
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


def test_same_idea_saved_twice_at_once(
    client: TestClient,
    session_factory: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Deux POST simultanés : le second voit la contrainte d'unicité et renvoie l'idée gardée."""
    real_ideas_of = saved_ideas.ideas_of

    def other_request_first(session: Session, user_id: int) -> list[SavedIdea]:
        # L'autre requête insère la même idée entre la vérification et l'insertion.
        with session_factory() as other:
            other.add(SavedIdea(user_id=user_id, topic="Les fractales", topic_key="les fractales"))
            other.commit()
        monkeypatch.setattr(saved_ideas, "ideas_of", real_ideas_of)
        return []

    monkeypatch.setattr(saved_ideas, "ideas_of", other_request_first)

    saved = client.post("/api/ideas", json={"topic": "Les fractales"})

    assert saved.status_code == 200, saved.text
    assert [i["id"] for i in client.get("/api/ideas").json()] == [saved.json()["id"]]


def test_key_stays_within_the_column(client: TestClient) -> None:
    """« ß » devient « ss » en minuscules comparables : la clé ne dépasse pas 200 signes."""
    assert len(saved_ideas.topic_key("ß" * 200)) == saved_ideas.TOPIC_MAX
    saved = client.post("/api/ideas", json={"topic": "ß" * 200})
    assert saved.status_code == 200, saved.text
    assert client.post("/api/ideas", json={"topic": "ß" * 200}).json() == saved.json()
