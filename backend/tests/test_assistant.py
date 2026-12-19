"""Assistant global : profil et progression dans la consigne, mémoire, historique."""

from collections.abc import Callable

from fastapi.testclient import TestClient

from tests.conftest import LESSON, PLAN, FakeProvider


def test_assistant_knows_profile_and_remembers(
    client: TestClient, fake_provider: FakeProvider
) -> None:
    fake_provider.responses.extend(PLAN)
    course_id = client.post("/api/courses", json={"topic": "électricité"}).json()["id"]
    lesson_id = client.get(f"/api/courses/{course_id}").json()["levels"][0]["modules"][1][
        "lessons"
    ][0]["id"]
    fake_provider.responses.append(LESSON)
    client.post(f"/api/lessons/{lesson_id}/generate")
    client.post(f"/api/lessons/{lesson_id}/progress", json={"correct": 0, "total": 1})
    client.post("/api/profile/notes", json={"kind": "preference", "text": "Aime les schémas"})

    fake_provider.responses.append(
        {
            "answer": "Tu as commencé l'électricité : 1/3 leçons.",
            "remember": [
                {
                    "kind": "difficulty",
                    "text": "Confond tension et courant",
                    "domain": "électricité",
                },
                {"kind": "preference", "text": "aime les schémas", "domain": None},  # déjà connu
            ],
        }
    )
    response = client.post("/api/assistant", json={"content": "Fais mon bilan"})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["message"]["content"].startswith("Tu as commencé")
    assert [n["text"] for n in body["remembered"]] == ["Confond tension et courant"]
    prompt = fake_provider.prompts[-1]
    assert "- Aime les schémas" in prompt
    assert "Les circuits électriques (sujet : électricité" in prompt and "1/3 leçons" in prompt
    assert "Message de l'élève : Fais mon bilan" in prompt

    notes = client.get("/api/profile").json()["notes"]
    assert {(n["kind"], n["source"]) for n in notes} == {
        ("preference", "user"),
        ("difficulty", "assistant"),
    }

    fake_provider.responses.append({"answer": "Essaie l'optique.", "remember": []})
    client.post("/api/assistant", json={"content": "Et ensuite ?"})
    assert "Assistant : Tu as commencé" in fake_provider.prompts[-1]  # historique gardé
    assert [m["role"] for m in client.get("/api/assistant").json()] == [
        "user",
        "assistant",
        "user",
        "assistant",
    ]
    assert client.delete("/api/assistant").status_code == 204
    assert client.get("/api/assistant").json() == []


def test_assistant_errors_and_privacy(
    client: TestClient, fake_provider: FakeProvider, new_client: Callable[[str], TestClient]
) -> None:
    failed = client.post("/api/assistant", json={"content": "Bonjour"})
    assert failed.status_code == 424
    assert client.get("/api/assistant").json() == []  # rien enregistré
    assert client.post("/api/assistant", json={"content": ""}).status_code == 422

    fake_provider.responses.append({"answer": "Salut", "remember": []})
    client.post("/api/assistant", json={"content": "Bonjour"})
    other = new_client("ami@example.com")
    assert other.get("/api/assistant").json() == []
    other.delete("/api/assistant")
    assert len(client.get("/api/assistant").json()) == 2
