"""IA des assistants (ASR-10) : une IA par défaut dans Réglages pour l'assistant, la révision
avec l'assistant et la révision d'examen, choisie parmi les IA de secours, et modifiable dans
la discussion."""

from collections.abc import Callable
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.ai import routes as ai_routes
from tests.conftest import FakeProvider
from tests.test_ai_roles import Named, add
from tests.test_coach import _course, _step
from tests.test_revision import _create as _revision_course

USES_OFF = {"assistant": None, "coach": None, "coach_exam": None}


@pytest.fixture
def built(monkeypatch: pytest.MonkeyPatch) -> dict[str, Named]:
    """Faux fournisseurs construits par modèle, à la place des vrais."""
    out: dict[str, Named] = {}

    def build(conn: Any, is_admin: bool) -> Any:
        return out.setdefault(conn.model, Named(conn.model, []))

    monkeypatch.setattr(ai_routes, "build_provider", build)
    return out


def _two_models(client: TestClient) -> int:
    """Une connexion, deux modèles classés dans les IA de secours ; renvoie la connexion."""
    conn = add(client, "openai", label="Perso", model="o-mini", secret="k")
    ranked = client.put(
        "/api/settings/fallbacks",
        json={
            "entries": [
                {"connection_id": conn, "model": "o-max"},
                {"connection_id": conn, "model": "o-mini"},
            ]
        },
    )
    assert ranked.status_code == 200, ranked.text
    return conn


def test_assistant_ais_are_chosen_among_the_fallbacks(
    client: TestClient, new_client: Callable[[str], TestClient]
) -> None:
    conn = _two_models(client)
    got = client.get("/api/settings").json()
    assert [(f["model"], f["provider"]) for f in got["fallbacks"]] == [
        ("o-max", "OpenAI"),
        ("o-mini", "OpenAI"),
    ]
    assert got["uses"] == {}

    saved = client.put(
        "/api/settings/uses",
        json={**USES_OFF, "coach": {"connection_id": conn, "model": "o-mini"}},
    )
    assert saved.status_code == 200, saved.text
    assert saved.json()["uses"] == {"coach": {"connection_id": conn, "model": "o-mini"}}

    # Un modèle hors de la liste des IA de secours est refusé.
    outside = client.put(
        "/api/settings/uses", json={"assistant": {"connection_id": conn, "model": "o-autre"}}
    )
    assert outside.status_code == 422

    # La connexion d'un autre compte aussi.
    other = new_client("autre@example.com")
    assert (
        other.put(
            "/api/settings/uses", json={"assistant": {"connection_id": conn, "model": "o-max"}}
        ).status_code
        == 422
    )
    assert other.get("/api/settings").json()["uses"] == {}

    # Supprimer la connexion retire le choix.
    client.delete(f"/api/settings/connections/{conn}")
    assert client.get("/api/settings").json()["uses"] == {}


def test_revision_uses_its_default_ai_and_can_change_it_in_the_session(
    client: TestClient,
    fake_provider: FakeProvider,
    built: dict[str, Named],
    new_client: Callable[[str], TestClient],
) -> None:
    conn = _two_models(client)
    course = _course(client, fake_provider)
    client.put(
        "/api/settings/uses",
        json={**USES_OFF, "coach": {"connection_id": conn, "model": "o-mini"}},
    )
    built["o-mini"] = Named("o-mini", [_step("Bonjour, par o-mini.")])
    started = client.post(f"/api/courses/{course['id']}/coach", json={"diagnostic": False})
    assert started.status_code == 201, started.text
    session = started.json()["session"]
    assert session["ai"] is None  # celle des réglages
    assert session["turns"][0]["content"] == "Bonjour, par o-mini."
    assert not fake_provider.responses  # l'IA principale n'a pas servi

    # Changée dans la discussion : les tours suivants passent par elle.
    changed = client.put(
        f"/api/coach/{session['id']}/ai", json={"ai": {"connection_id": conn, "model": "o-max"}}
    )
    assert changed.status_code == 200, changed.text
    assert changed.json()["ai"] == {"connection_id": conn, "model": "o-max"}
    built["o-max"] = Named("o-max", [_step("Suite, par o-max.")])
    turn = client.post(f"/api/coach/{session['id']}/turns", json={"message": "Continue"})
    assert turn.status_code == 200, turn.text
    assert turn.json()["session"]["turns"][-1]["content"] == "Suite, par o-max."

    # Hors de la liste : refusé ; None : retour à l'IA des réglages.
    wrong = client.put(
        f"/api/coach/{session['id']}/ai", json={"ai": {"connection_id": conn, "model": "x"}}
    )
    assert wrong.status_code == 422
    back = client.put(f"/api/coach/{session['id']}/ai", json={"ai": None})
    assert back.json()["ai"] is None
    built["o-mini"].responses.append(_step("Retour à o-mini."))
    again = client.post(f"/api/coach/{session['id']}/turns", json={"message": "Encore"})
    assert again.json()["session"]["turns"][-1]["content"] == "Retour à o-mini."

    # Séance d'un autre compte : introuvable.
    other = new_client("autre@example.com")
    assert other.put(f"/api/coach/{session['id']}/ai", json={"ai": None}).status_code == 404

    # Choisie dès le départ.
    built["o-max"].responses.append(_step("Départ par o-max."))
    chosen = client.post(
        f"/api/courses/{course['id']}/coach",
        json={"diagnostic": False, "ai": {"connection_id": conn, "model": "o-max"}},
    )
    assert chosen.status_code == 201, chosen.text
    assert chosen.json()["session"]["ai"] == {"connection_id": conn, "model": "o-max"}
    assert chosen.json()["session"]["turns"][0]["content"] == "Départ par o-max."


def test_exam_revision_has_its_own_default_ai(
    client: TestClient, fake_provider: FakeProvider, built: dict[str, Named]
) -> None:
    conn = _two_models(client)
    exam = _revision_course(client, fake_provider)
    normal = _course(client, fake_provider)
    client.put(
        "/api/settings/uses",
        json={
            "assistant": None,
            "coach": {"connection_id": conn, "model": "o-mini"},
            "coach_exam": {"connection_id": conn, "model": "o-max"},
        },
    )
    built["o-max"] = Named("o-max", [_step("Examen, par o-max.")])
    built["o-mini"] = Named("o-mini", [_step("Cours, par o-mini.")])
    first = client.post(f"/api/courses/{exam['id']}/coach", json={"diagnostic": False})
    assert first.json()["session"]["turns"][0]["content"] == "Examen, par o-max."
    second = client.post(f"/api/courses/{normal['id']}/coach", json={"diagnostic": False})
    assert second.json()["session"]["turns"][0]["content"] == "Cours, par o-mini."

    # Sans IA d'examen : celle de la révision.
    client.put(
        "/api/settings/uses",
        json={**USES_OFF, "coach": {"connection_id": conn, "model": "o-mini"}},
    )
    built["o-mini"].responses.append(_step("Examen, par o-mini."))
    third = client.post(f"/api/courses/{exam['id']}/coach", json={"diagnostic": False})
    assert third.json()["session"]["turns"][0]["content"] == "Examen, par o-mini."


def test_assistant_uses_its_default_ai_or_the_one_picked_in_the_chat(
    client: TestClient, fake_provider: FakeProvider, built: dict[str, Named]
) -> None:
    conn = _two_models(client)
    # Sans choix : l'IA principale.
    fake_provider.responses.append({"answer": "Par la principale.", "remember": []})
    assert client.post("/api/assistant", json={"content": "Salut"}).json()["message"][
        "content"
    ] == ("Par la principale.")

    client.put(
        "/api/settings/uses",
        json={**USES_OFF, "assistant": {"connection_id": conn, "model": "o-mini"}},
    )
    built["o-mini"] = Named("o-mini", [{"answer": "Par o-mini.", "remember": []}])
    reply = client.post("/api/assistant", json={"content": "Salut"})
    assert reply.json()["message"]["content"] == "Par o-mini."

    built["o-max"] = Named("o-max", [{"answer": "Par o-max.", "remember": []}])
    picked = client.post(
        "/api/assistant",
        json={"content": "Salut", "ai": {"connection_id": conn, "model": "o-max"}},
    )
    assert picked.json()["message"]["content"] == "Par o-max."
    refused = client.post(
        "/api/assistant",
        json={"content": "Salut", "ai": {"connection_id": conn, "model": "x"}},
    )
    assert refused.status_code == 422


def test_course_discussion_uses_the_assistant_ai_too(
    client: TestClient, fake_provider: FakeProvider, built: dict[str, Named]
) -> None:
    conn = _two_models(client)
    course = _course(client, fake_provider)
    client.put(
        "/api/settings/uses",
        json={**USES_OFF, "assistant": {"connection_id": conn, "model": "o-mini"}},
    )
    built["o-mini"] = Named("o-mini", [{"answer": "Réponse d'o-mini.", "used_sources": []}])
    built["o-max"] = Named("o-max", [{"answer": "Réponse d'o-max.", "used_sources": []}])
    question = [{"role": "user", "content": "C'est quoi un volt ?"}]
    first = client.post("/api/chat", json={"messages": question, "course_id": course["id"]})
    assert first.status_code == 200, first.text
    picked = client.post(
        "/api/chat",
        json={
            "messages": question,
            "course_id": course["id"],
            "ai": {"connection_id": conn, "model": "o-max"},
        },
    )
    assert picked.status_code == 200, picked.text
    assert first.json()["answer"] == "Réponse d'o-mini."
    assert picked.json()["answer"] == "Réponse d'o-max."
